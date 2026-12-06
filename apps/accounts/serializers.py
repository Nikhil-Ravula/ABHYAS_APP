"""Serializers for user registration, login, profile, and password management."""
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from apps.academics.models import Branch, Regulation

User = get_user_model()


class UserProfileSerializer(serializers.ModelSerializer):
    preferred_branch_code = serializers.CharField(
        source='preferred_branch.code',
        read_only=True,
        default=None,
    )
    preferred_regulation_code = serializers.CharField(
        source='preferred_regulation.code',
        read_only=True,
        default=None,
    )
    role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'full_name',
            'preferred_branch',
            'preferred_branch_code',
            'preferred_regulation',
            'preferred_regulation_code',
            'role',
            'date_joined',
        )
        read_only_fields = ('id', 'username', 'role', 'date_joined')

    def get_role(self, obj) -> str:
        if obj.is_superuser:
            return 'admin'
        if obj.is_staff:
            return 'staff'
        return 'student'

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        qs = User.objects.filter(email__iexact=normalized)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return normalized


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(min_length=3, max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={'input_type': 'password'})
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default='')
    preferred_branch = serializers.PrimaryKeyRelatedField(
        queryset=Branch.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    preferred_regulation = serializers.PrimaryKeyRelatedField(
        queryset=Regulation.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )

    def validate_username(self, value: str) -> str:
        cleaned = value.strip()
        if User.objects.filter(username__iexact=cleaned).exists():
            raise serializers.ValidationError('This username is already taken.')
        return cleaned

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return normalized

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    def create(self, validated_data):
        password = validated_data.pop('password')
        return User.objects.create_user(password=password, **validated_data)


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(help_text='Username or email address')
    password = serializers.CharField(write_only=True, style={'input_type': 'password'})

    def validate(self, attrs):
        identifier = attrs.get('identifier', '').strip()
        password = attrs.get('password', '')

        username = identifier
        if '@' in identifier:
            matched_user = User.objects.filter(email__iexact=identifier).first()
            if matched_user:
                username = matched_user.username
        else:
            matched_user = User.objects.filter(username__iexact=identifier).first()
            if matched_user:
                username = matched_user.username

        user = authenticate(
            request=self.context.get('request'),
            username=username,
            password=password,
        )
        if user is None or not user.is_active:
            raise serializers.ValidationError('Invalid credentials.')

        attrs['user'] = user
        return attrs


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()

    def validate_refresh(self, value: str) -> str:
        try:
            self.token = RefreshToken(value)
        except Exception as exc:
            raise serializers.ValidationError('Invalid or expired refresh token.') from exc
        return value

    def save(self, **kwargs):
        self.token.blacklist()


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value: str) -> str:
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError('Current password is incorrect.')
        return value

    def validate_new_password(self, value: str) -> str:
        validate_password(value, user=self.context['request'].user)
        return value

    def save(self, **kwargs):
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password', 'updated_at'])
        return user


class AdminUserSummarySerializer(UserProfileSerializer):
    """Superuser user directory entry with aggregated activity counts."""

    searches_count = serializers.IntegerField(read_only=True, default=0)
    downloads_count = serializers.IntegerField(read_only=True, default=0)
    views_count = serializers.IntegerField(read_only=True, default=0)
    bookmarks_count = serializers.IntegerField(read_only=True, default=0)
    submissions_count = serializers.SerializerMethodField()

    class Meta(UserProfileSerializer.Meta):
        fields = UserProfileSerializer.Meta.fields + (
            'is_active',
            'last_login',
            'searches_count',
            'downloads_count',
            'views_count',
            'bookmarks_count',
            'submissions_count',
        )

    def get_submissions_count(self, obj) -> int:
        pyq = getattr(obj, 'pyq_submissions_count', 0) or 0
        iq = getattr(obj, 'iq_submissions_count', 0) or 0
        return int(pyq) + int(iq)


