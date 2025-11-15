from rest_framework import serializers
from django.contrib.auth import authenticate
from .models import User, Hive, SensorData, Alert, Notification
from rest_framework import viewsets, status

class UserRegistrationSerializer(serializers.ModelSerializer):
    """User registration serializer"""
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)
    
    class Meta:
        model = User
        fields = ['username', 'email', 'password', 'password_confirm', 
                  'wilaya_code', 'wilaya_name', 'phone']
    
    def validate(self, data):
        if data['password'] != data['password_confirm']:
            raise serializers.ValidationError("Passwords don't match")
        return data
    
    def create(self, validated_data):
        validated_data.pop('password_confirm')
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password'],
            wilaya_code=validated_data['wilaya_code'],
            wilaya_name=validated_data['wilaya_name'],
            phone=validated_data.get('phone', '')
        )
        return user

class UserLoginSerializer(serializers.Serializer):
    """User login serializer"""
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    
    def validate(self, data):
        email = data.get('email')
        password = data.get('password')
        
        if email and password:
            user = authenticate(username=email, password=password)
            if not user:
                raise serializers.ValidationError("Invalid credentials")
            if not user.is_active:
                raise serializers.ValidationError("User account is disabled")
        else:
            raise serializers.ValidationError("Must include email and password")
        
        data['user'] = user
        return data

class UserSerializer(serializers.ModelSerializer):
    """User profile serializer"""
    hives_count = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'wilaya_code', 'wilaya_name', 
                  'phone', 'hives_count', 'date_joined']
        read_only_fields = ['id', 'date_joined']
    
    def get_hives_count(self, obj):
        return obj.hives.filter(is_active=True).count()

class HiveSerializer(serializers.ModelSerializer):
    """Hive serializer for list/detail views"""
    owner_name = serializers.CharField(source='owner.username', read_only=True)
    status = serializers.ReadOnlyField()
    latest_reading = serializers.SerializerMethodField()
    active_alerts_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Hive
        fields = ['id', 'hive_id', 'name', 'owner', 'owner_name', 
                  'latitude', 'longitude', 'is_active', 'status',
                  'created_at', 'last_reading_at', 'latest_reading',
                  'active_alerts_count']
        read_only_fields = ['id', 'created_at', 'last_reading_at']
    
    def get_latest_reading(self, obj):
        latest = obj.readings.first()
        if latest:
            return {
                'temperature': latest.temperature,
                'humidity': latest.humidity,
                'weight': latest.weight,
                'co2': latest.co2,
                'vibration': latest.vibration,
                'timestamp': latest.timestamp
            }
        return None
    
    def get_active_alerts_count(self, obj):
        return obj.alerts.filter(is_active=True).count()

class HiveCreateSerializer(serializers.ModelSerializer):
    """Hive creation serializer (admin only)"""
    class Meta:
        model = Hive
        fields = ['hive_id', 'name', 'owner', 'latitude', 'longitude']

class SensorDataSerializer(serializers.ModelSerializer):
    """Sensor data serializer"""
    hive_id = serializers.CharField(source='hive.hive_id', read_only=True)
    
    class Meta:
        model = SensorData
        fields = ['id', 'hive', 'hive_id', 'temperature', 'humidity', 
                  'weight', 'co2', 'vibration', 'latitude', 'longitude',
                  'timestamp', 'received_at']
        read_only_fields = ['id', 'received_at']

class SensorDataCreateSerializer(serializers.ModelSerializer):
    """Sensor data creation (from hardware/simulator)"""
    hive_id = serializers.CharField(write_only=True)
    
    class Meta:
        model = SensorData
        fields = ['hive_id', 'temperature', 'humidity', 'weight', 
                  'co2', 'vibration', 'latitude', 'longitude', 'timestamp']
    
    def validate_hive_id(self, value):
        try:
            hive = Hive.objects.get(hive_id=value, is_active=True)
            return value
        except Hive.DoesNotExist:
            raise serializers.ValidationError(f"Hive with ID {value} not found")
    
    def create(self, validated_data):
        hive_id = validated_data.pop('hive_id')
        hive = Hive.objects.get(hive_id=hive_id)
        return SensorData.objects.create(hive=hive, **validated_data)

class AlertSerializer(serializers.ModelSerializer):
    """Alert serializer"""
    hive_id = serializers.CharField(source='hive.hive_id', read_only=True)
    hive_name = serializers.CharField(source='hive.name', read_only=True)
    
    class Meta:
        model = Alert
        fields = ['id', 'hive', 'hive_id', 'hive_name', 'alert_type', 
                  'severity', 'message', 'value', 'threshold', 'is_active',
                  'created_at', 'resolved_at', 'notification_sent']
        read_only_fields = ['id', 'created_at']

class NotificationSerializer(serializers.ModelSerializer):
    """Notification serializer"""
    class Meta:
        model = Notification
        fields = ['id', 'title', 'message', 'is_read', 'created_at', 'alert']
        read_only_fields = ['id', 'created_at']


class HiveCreateSerializer(serializers.ModelSerializer):
    """Hive creation serializer (admin only, owner optional)"""
    owner = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), required=False, allow_null=True)

    class Meta:
        model = Hive
        fields = ['hive_id', 'name', 'owner', 'latitude', 'longitude', 'is_active']


