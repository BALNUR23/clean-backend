from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import serializers

from common.i18n import role_label, status_label
from .models import HourlyRateHistory, PayrollCompensation, PayrollRecord


User = get_user_model()


class MonthQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=2000, max_value=2100)
    month = serializers.IntegerField(min_value=1, max_value=12)


class PayrollRecalculateSerializer(MonthQuerySerializer):
    pass


class PayrollRecordSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    is_calculated = serializers.BooleanField(read_only=True, default=True)
    status_label = serializers.SerializerMethodField()
    pay_type = serializers.SerializerMethodField()
    hourly_rate = serializers.SerializerMethodField()
    minute_rate = serializers.SerializerMethodField()
    fixed_salary = serializers.SerializerMethodField()
    salary_amount = serializers.SerializerMethodField()
    total_amount = serializers.SerializerMethodField()
    advances = serializers.SerializerMethodField()
    worked_days = serializers.SerializerMethodField()
    planned_days = serializers.SerializerMethodField()
    period = serializers.SerializerMethodField()

    class Meta:
        model = PayrollRecord
        fields = (
            "id",
            "user",
            "username",
            "month",
            "total_hours",
            "total_salary",
            "bonus",
            "status",
            "status_label",
            "calculated_at",
            "paid_at",
            "is_calculated",
            "pay_type",
            "hourly_rate",
            "minute_rate",
            "fixed_salary",
            "salary_amount",
            "total_amount",
            "advances",
            "worked_days",
            "planned_days",
            "period",
        )
        read_only_fields = ("calculated_at", "paid_at", "is_calculated")

    def get_status_label(self, obj):
        request = self.context.get("request")
        lang = getattr(request, "LANGUAGE_CODE", "ru") if request else "ru"
        return status_label(obj.status, lang)

    @staticmethod
    def _compensation(user):
        return getattr(user, "payroll_compensation", None)

    def get_pay_type(self, obj):
        comp = self._compensation(obj.user)
        if comp:
            return "fixed" if comp.pay_type == PayrollCompensation.PayType.FIXED_SALARY else comp.pay_type
        return "hourly"

    def get_hourly_rate(self, obj):
        comp = self._compensation(obj.user)
        if comp:
            return comp.hourly_rate
        return getattr(obj.user, "current_hourly_rate", Decimal("0.00"))

    def get_minute_rate(self, obj):
        comp = self._compensation(obj.user)
        if comp:
            return comp.minute_rate
        return Decimal("0.00")

    def get_fixed_salary(self, obj):
        comp = self._compensation(obj.user)
        if comp:
            return comp.fixed_salary
        return Decimal("0.00")

    def get_salary_amount(self, obj):
        return obj.total_salary

    def get_total_amount(self, obj):
        return obj.total_salary

    def get_advances(self, obj):
        return Decimal("0.00")

    def get_worked_days(self, obj):
        return int((Decimal(obj.total_hours or 0) / Decimal("8.00")).quantize(Decimal("1")))

    def get_planned_days(self, obj):
        return 20

    def get_period(self, obj):
        return {
            "id": obj.id,
            "status": obj.status,
            "label": self.get_status_label(obj),
            "month": obj.month,
        }


class PayrollRecordStatusSerializer(serializers.Serializer):
    status = serializers.CharField()

    def validate_status(self, value: str):
        normalized = str(value or "").strip().upper()
        if normalized == "CALCULATED":
            return PayrollRecord.Status.CALCULATED
        if normalized == "PAID":
            return PayrollRecord.Status.PAID
        if normalized == "DELAYED":
            # Keep delayed state explicitly for frontend workflow.
            # DB field is CharField and accepts this value.
            return "delayed"
        raise serializers.ValidationError("Unsupported status. Use CALCULATED, PAID or DELAYED.")


class HourlyRateUpdateSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(min_value=1)
    rate = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    start_date = serializers.DateField(required=False)

    def to_internal_value(self, data):
        payload = dict(data)

        if "user_id" not in payload:
            for key in ("userId", "user", "employee_id"):
                if key in data and data.get(key) not in (None, ""):
                    payload["user_id"] = data.get(key)
                    break

        if "rate" not in payload:
            for key in ("hourly_rate", "hourlyRate"):
                if key in data and data.get(key) not in (None, ""):
                    payload["rate"] = data.get(key)
                    break

        return super().to_internal_value(payload)

    def validate_user_id(self, value: int):
        if not User.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("User not found.")
        return value

    def validate_start_date(self, value: date):
        if value.year < 2000 or value.year > 2100:
            raise serializers.ValidationError("Invalid start_date.")
        return value


class PayrollCompensationUpdateSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(min_value=1)
    pay_type = serializers.ChoiceField(choices=PayrollCompensation.PayType.choices)
    hourly_rate = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False)
    minute_rate = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False)
    fixed_salary = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False)
    start_date = serializers.DateField(required=False)

    def to_internal_value(self, data):
        payload = dict(data)

        if "user_id" not in payload:
            for key in ("userId", "user", "employee_id"):
                if key in data and data.get(key) not in (None, ""):
                    payload["user_id"] = data.get(key)
                    break

        if "pay_type" not in payload:
            if "employment_type" in data and data.get("employment_type") not in (None, ""):
                employment_type = str(data.get("employment_type") or "").strip().lower()
                if employment_type == "fixed":
                    payload["pay_type"] = PayrollCompensation.PayType.FIXED_SALARY
                elif employment_type == "daily":
                    payload["pay_type"] = PayrollCompensation.PayType.MINUTE
                else:
                    payload["pay_type"] = employment_type
            for key in ("payModel", "pay_model", "model", "type"):
                if key in data and data.get(key) not in (None, ""):
                    payload["pay_type"] = data.get(key)
                    break
        else:
            raw_pay_type = str(payload.get("pay_type") or "").strip().lower()
            if raw_pay_type == "fixed":
                payload["pay_type"] = PayrollCompensation.PayType.FIXED_SALARY

        if "hourly_rate" not in payload and "hourlyRate" in data:
            payload["hourly_rate"] = data.get("hourlyRate")
        if "minute_rate" not in payload and "minuteRate" in data:
            payload["minute_rate"] = data.get("minuteRate")
        if "fixed_salary" not in payload and "fixedSalary" in data:
            payload["fixed_salary"] = data.get("fixedSalary")

        base_salary = data.get("base_salary")
        if base_salary not in (None, ""):
            normalized_pay_type = str(payload.get("pay_type") or "").strip().lower()
            if normalized_pay_type == PayrollCompensation.PayType.FIXED_SALARY:
                payload.setdefault("fixed_salary", base_salary)
            elif normalized_pay_type == PayrollCompensation.PayType.MINUTE:
                payload.setdefault("minute_rate", base_salary)
            elif normalized_pay_type == PayrollCompensation.PayType.HOURLY:
                payload.setdefault("hourly_rate", base_salary)

        if "pay_type" not in payload or payload.get("pay_type") in (None, ""):
            if payload.get("fixed_salary") not in (None, ""):
                payload["pay_type"] = PayrollCompensation.PayType.FIXED_SALARY
            elif payload.get("minute_rate") not in (None, ""):
                payload["pay_type"] = PayrollCompensation.PayType.MINUTE
            elif payload.get("hourly_rate") not in (None, ""):
                payload["pay_type"] = PayrollCompensation.PayType.HOURLY

        return super().to_internal_value(payload)

    def validate_user_id(self, value: int):
        if not User.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("User not found.")
        return value

    def validate(self, attrs):
        pay_type = attrs["pay_type"]
        if pay_type == PayrollCompensation.PayType.HOURLY and "hourly_rate" not in attrs:
            raise serializers.ValidationError({"hourly_rate": ["hourly_rate is required for hourly pay type."]})
        if pay_type == PayrollCompensation.PayType.MINUTE and "minute_rate" not in attrs:
            raise serializers.ValidationError({"minute_rate": ["minute_rate is required for minute pay type."]})
        if pay_type == PayrollCompensation.PayType.FIXED_SALARY and "fixed_salary" not in attrs:
            raise serializers.ValidationError({"fixed_salary": ["fixed_salary is required for fixed salary pay type."]})
        return attrs


class PayrollCompensationSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    role = serializers.SerializerMethodField()
    role_label = serializers.SerializerMethodField()
    current_hourly_rate = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    employment_type = serializers.SerializerMethodField()
    base_salary = serializers.SerializerMethodField()
    currency = serializers.SerializerMethodField()
    is_active = serializers.SerializerMethodField()

    class Meta:
        model = PayrollCompensation
        fields = (
            "id",
            "user",
            "username",
            "role",
            "role_label",
            "pay_type",
            "hourly_rate",
            "minute_rate",
            "fixed_salary",
            "current_hourly_rate",
            "employment_type",
            "base_salary",
            "currency",
            "is_active",
            "updated_at",
        )

    def get_role(self, obj):
        role_name = str(getattr(getattr(obj.user, "role", None), "name", "")).upper()
        mapping = {
            "SUPER_ADMIN": "superadmin",
            "ADMINISTRATOR": "administrator",
            "ADMIN": "admin",
            "TEAMLEAD": "projectmanager",
            "EMPLOYEE": "employee",
            "INTERN": "intern",
            "DEPARTMENT_HEAD": "department_head",
            "DEPARTMENTHEAD": "department_head",
        }
        return mapping.get(role_name, role_name.lower())

    def get_role_label(self, obj):
        request = self.context.get("request")
        lang = getattr(request, "LANGUAGE_CODE", "ru") if request else "ru"
        return role_label(self.get_role(obj), lang)

    def get_employment_type(self, obj):
        if obj.pay_type == PayrollCompensation.PayType.FIXED_SALARY:
            return "fixed"
        if obj.pay_type == PayrollCompensation.PayType.MINUTE:
            return "daily"
        return "hourly"

    def get_base_salary(self, obj):
        if obj.pay_type == PayrollCompensation.PayType.FIXED_SALARY:
            return obj.fixed_salary
        if obj.pay_type == PayrollCompensation.PayType.MINUTE:
            return obj.minute_rate
        return obj.hourly_rate

    def get_currency(self, obj):
        return "KGS"

    def get_is_active(self, obj):
        return True

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if str(data.get("pay_type")) == PayrollCompensation.PayType.FIXED_SALARY:
            data["pay_type"] = "fixed"
        return data


class HourlyRateHistorySerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = HourlyRateHistory
        fields = ("id", "user", "username", "rate", "start_date", "created_at")
        read_only_fields = ("created_at",)
