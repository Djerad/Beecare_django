from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, IsAdminUser, AllowAny
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import authenticate
from rest_framework.exceptions import PermissionDenied  # Import this
from django.utils import timezone
from datetime import timedelta
from .models import User, Hive, SensorData, Alert, Notification
from .serializers import (
    UserRegistrationSerializer, UserLoginSerializer, UserSerializer,
    HiveSerializer, HiveCreateSerializer, SensorDataSerializer,
    SensorDataCreateSerializer, AlertSerializer, NotificationSerializer
)
from api import models

# ============= Authentication Views =============

@api_view(['POST'])
@permission_classes([AllowAny])
def register(request):
    """User registration endpoint"""
    serializer = UserRegistrationSerializer(data=request.data)
    if serializer.is_valid():
        user = serializer.save()
        
        # Generate JWT tokens
        refresh = RefreshToken.for_user(user)
        
        return Response({
            'user': UserSerializer(user).data,
            'tokens': {
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            },
            'message': 'Registration successful'
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

@api_view(['POST'])
@permission_classes([AllowAny])
def login(request):
    """User login endpoint"""
    serializer = UserLoginSerializer(data=request.data)
    if serializer.is_valid():
        user = serializer.validated_data['user']
        
        # Generate JWT tokens
        refresh = RefreshToken.for_user(user)
        
        return Response({
            'user': UserSerializer(user).data,
            'tokens': {
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            },
            'message': 'Login successful'
        })
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def profile(request):
    """Get current user profile"""
    serializer = UserSerializer(request.user)
    return Response(serializer.data)


@api_view(['PUT', 'PATCH'])
@permission_classes([IsAuthenticated])
def update_profile(request):
    """Update user profile"""
    serializer = UserSerializer(request.user, data=request.data, partial=True)
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# ============= Hive Views =============
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied  # ← Add this import
from django.utils import timezone
from datetime import timedelta
from django.db import models

class HiveViewSet(viewsets.ModelViewSet):
    """Hive management viewset"""
    permission_classes = [AllowAny]  # Allow unauthenticated access
    
    def get_serializer_class(self):
        if self.action == 'create':
            return HiveCreateSerializer
        return HiveSerializer
    
    def get_queryset(self):
        """Users see only their hives, admins see all"""
        # Check if user is authenticated
        if self.request.user.is_authenticated:
            if self.request.user.is_staff:
                return Hive.objects.all()
            return Hive.objects.filter(owner=self.request.user)
        return Hive.objects.none()  # Empty queryset for anonymous users
    
    def perform_create(self, serializer):
        """Handle hive creation with proper owner assignment"""
        # Check if user is authenticated
        if not self.request.user.is_authenticated:
            raise PermissionDenied("Authentication required to create hives")
        
        # Check if user is admin
        if not self.request.user.is_staff:
            raise PermissionDenied("Only admins can create hives")
        
        # Get owner_id from request data
        owner_id = self.request.data.get('owner_id')
        
        if owner_id:
            # Admin is creating hive for another user
            from django.contrib.auth import get_user_model
            User = get_user_model()
            try:
                owner = User.objects.get(id=owner_id)
                serializer.save(owner=owner)
            except User.DoesNotExist:
                raise PermissionDenied(f"User with id {owner_id} does not exist")
        else:
            # Admin is creating hive for themselves
            serializer.save(owner=self.request.user)
    
    @action(detail=True, methods=['get'])
    def live_data(self, request, pk=None):
        """Get latest sensor data for a hive"""
        hive = self.get_object()
        latest = hive.readings.first()
        
        if not latest:
            return Response({'message': 'No data available'}, 
                          status=status.HTTP_404_NOT_FOUND)
        
        serializer = SensorDataSerializer(latest)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def history(self, request, pk=None):
        """Get historical sensor data for a hive"""
        hive = self.get_object()
        
        # Parse query parameters
        hours = int(request.query_params.get('hours', 24))
        limit = int(request.query_params.get('limit', 100))
        
        # Get data from last N hours
        start_time = timezone.now() - timedelta(hours=hours)
        readings = hive.readings.filter(timestamp__gte=start_time)[:limit]
        
        serializer = SensorDataSerializer(readings, many=True)
        return Response({
            'hive_id': hive.hive_id,
            'hours': hours,
            'count': readings.count(),
            'data': serializer.data
        })
    
    @action(detail=True, methods=['get'])
    def alerts(self, request, pk=None):
        """Get alerts for a hive"""
        hive = self.get_object()
        active_only = request.query_params.get('active', 'true').lower() == 'true'
        
        alerts = hive.alerts.all()
        if active_only:
            alerts = alerts.filter(is_active=True)
        
        serializer = AlertSerializer(alerts[:50], many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def statistics(self, request, pk=None):
        """Get statistics for a hive"""
        hive = self.get_object()
        hours = int(request.query_params.get('hours', 24))
        
        start_time = timezone.now() - timedelta(hours=hours)
        readings = hive.readings.filter(timestamp__gte=start_time)
        
        if not readings.exists():
            return Response({'message': 'No data available'})
        
        # Calculate statistics
        stats = {
            'temperature': {
                'avg': readings.aggregate(models.Avg('temperature'))['temperature__avg'],
                'min': readings.aggregate(models.Min('temperature'))['temperature__min'],
                'max': readings.aggregate(models.Max('temperature'))['temperature__max'],
            },
            'humidity': {
                'avg': readings.aggregate(models.Avg('humidity'))['humidity__avg'],
                'min': readings.aggregate(models.Min('humidity'))['humidity__min'],
                'max': readings.aggregate(models.Max('humidity'))['humidity__max'],
            },
            'weight': {
                'avg': readings.aggregate(models.Avg('weight'))['weight__avg'],
                'min': readings.aggregate(models.Min('weight'))['weight__min'],
                'max': readings.aggregate(models.Max('weight'))['weight__max'],
            },
            'co2': {
                'avg': readings.aggregate(models.Avg('co2'))['co2__avg'],
                'min': readings.aggregate(models.Min('co2'))['co2__min'],
                'max': readings.aggregate(models.Max('co2'))['co2__max'],
            },
            'vibration': {
                'avg': readings.aggregate(models.Avg('vibration'))['vibration__avg'],
                'min': readings.aggregate(models.Min('vibration'))['vibration__min'],
                'max': readings.aggregate(models.Max('vibration'))['vibration__max'],
            },
        }
        
        return Response({
            'hive_id': hive.hive_id,
            'period_hours': hours,
            'readings_count': readings.count(),
            'statistics': stats
        })

# ============= Sensor Data Views =============

@api_view(['POST'])
@permission_classes([AllowAny])  # Hardware/simulator doesn't need auth
def receive_sensor_data(request):
    """Receive sensor data from hardware or simulator"""
    serializer = SensorDataCreateSerializer(data=request.data)
    if serializer.is_valid():
        reading = serializer.save()
        
        # Check for alerts
        check_thresholds(reading)
        
        return Response({
            'message': 'Data received successfully',
            'reading_id': reading.id,
            'hive_id': reading.hive.hive_id
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

def check_thresholds(reading):
    """Check sensor values against thresholds and create alerts"""
    thresholds = {
        'temperature': {'warning': 35, 'critical': 40, 'low_critical': 10},
        'humidity': {'warning': 80, 'critical': 90, 'low_critical': 20},
        'co2': {'warning': 5000, 'critical': 8000},
        'vibration': {'warning': 0.5, 'critical': 0.8},
    }
    
    for sensor_type, limits in thresholds.items():
        value = getattr(reading, sensor_type)
        
        # Check high thresholds
        if 'critical' in limits and value >= limits['critical']:
            create_alert(reading.hive, sensor_type, 'critical', value, limits['critical'])
        elif 'warning' in limits and value >= limits['warning']:
            create_alert(reading.hive, sensor_type, 'warning', value, limits['warning'])
        
        # Check low thresholds
        if 'low_critical' in limits and value <= limits['low_critical']:
            create_alert(reading.hive, sensor_type, 'critical', value, limits['low_critical'], is_low=True)

def create_alert(hive, alert_type, severity, value, threshold, is_low=False):
    """Create an alert if it doesn't already exist"""
    # Check if similar alert exists in last hour
    one_hour_ago = timezone.now() - timedelta(hours=1)
    existing = Alert.objects.filter(
        hive=hive,
        alert_type=alert_type,
        severity=severity,
        is_active=True,
        created_at__gte=one_hour_ago
    ).first()
    
    if not existing:
        direction = "below" if is_low else "above"
        message = f"{alert_type.title()} is {direction} {severity} threshold: {value:.2f} (threshold: {threshold})"
        
        alert = Alert.objects.create(
            hive=hive,
            alert_type=alert_type,
            severity=severity,
            message=message,
            value=value,
            threshold=threshold
        )
        
        # Create notification for user
        Notification.objects.create(
            user=hive.owner,
            alert=alert,
            title=f"{severity.upper()}: {hive.hive_id}",
            message=message
        )

# ============= Alert Views =============

class AlertViewSet(viewsets.ReadOnlyModelViewSet):
    """Alert viewset - read only for users"""
    serializer_class = AlertSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        """Users see only alerts for their hives"""
        if self.request.user.is_staff:
            queryset = Alert.objects.all()
        else:
            queryset = Alert.objects.filter(hive__owner=self.request.user)
        
        # Filter by active status
        active_only = self.request.query_params.get('active', None)
        if active_only == 'true':
            queryset = queryset.filter(is_active=True)
        elif active_only == 'false':
            queryset = queryset.filter(is_active=False)
        
        return queryset
    
    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        """Resolve an alert"""
        alert = self.get_object()
        alert.resolve()
        return Response({'message': 'Alert resolved'})

# ============= Notification Views =============

class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    """Notification viewset"""
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)
    
    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        """Mark notification as read"""
        notification = self.get_object()
        notification.is_read = True
        notification.save()
        return Response({'message': 'Notification marked as read'})
    
    @action(detail=False, methods=['post'])
    def mark_all_read(self, request):
        """Mark all notifications as read"""
        count = self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({'message': f'{count} notifications marked as read'})
    






"""
Admin-specific API Views
Save as: api/admin_views.py
"""

from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAdminUser
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.db.models import Count, Avg, Max, Min, Q, Sum
from datetime import timedelta
from .models import Hive, SensorData, Alert, Notification
from .serializers import (
    HiveSerializer, HiveCreateSerializer, UserSerializer,
    SensorDataSerializer, AlertSerializer, NotificationSerializer
)

User = get_user_model()

# ============= Dashboard Statistics =============

@api_view(['GET'])
@permission_classes([AllowAny])
def admin_dashboard_stats(request):
    """
    Get overall system statistics for admin dashboard
    GET /api/admin/dashboard/stats/
    """
    # Time filters
    now = timezone.now()
    last_24h = now - timedelta(hours=24)
    last_7d = now - timedelta(days=7)
    last_30d = now - timedelta(days=30)
    
    # Users statistics
    total_users = User.objects.count()
    active_users = User.objects.filter(last_login__gte=last_7d).count()
    new_users_this_month = User.objects.filter(date_joined__gte=last_30d).count()
    
    # Hives statistics
    total_hives = Hive.objects.count()
    active_hives = Hive.objects.filter(is_active=True).count()
    online_hives = Hive.objects.filter(
        last_reading_at__gte=now - timedelta(minutes=5)
    ).count()
    offline_hives = active_hives - online_hives
    
    # Sensor data statistics
    total_readings = SensorData.objects.count()
    readings_24h = SensorData.objects.filter(timestamp__gte=last_24h).count()
    readings_7d = SensorData.objects.filter(timestamp__gte=last_7d).count()
    
    # Alerts statistics
    total_alerts = Alert.objects.count()
    active_alerts = Alert.objects.filter(is_active=True).count()
    critical_alerts = Alert.objects.filter(
        is_active=True, 
        severity='critical'
    ).count()
    alerts_24h = Alert.objects.filter(created_at__gte=last_24h).count()
    
    # Wilaya distribution
    wilaya_distribution = User.objects.values('wilaya_name').annotate(
        count=Count('id')
    ).order_by('-count')[:10]
    
    # Hive status distribution
    hive_status = {
        'online': online_hives,
        'offline': offline_hives,
        'inactive': Hive.objects.filter(is_active=False).count()
    }
    
    # Alert severity distribution
    alert_severity = {
        'critical': Alert.objects.filter(is_active=True, severity='critical').count(),
        'warning': Alert.objects.filter(is_active=True, severity='warning').count(),
        'info': Alert.objects.filter(is_active=True, severity='info').count(),
    }
    
    # Recent activity
    recent_hives = Hive.objects.order_by('-created_at')[:5]
    recent_hives_data = HiveSerializer(recent_hives, many=True).data
    
    return Response({
        'timestamp': now,
        'users': {
            'total': total_users,
            'active_7d': active_users,
            'new_30d': new_users_this_month,
            'by_wilaya': list(wilaya_distribution)
        },
        'hives': {
            'total': total_hives,
            'active': active_hives,
            'online': online_hives,
            'offline': offline_hives,
            'status_distribution': hive_status,
            'recent': recent_hives_data
        },
        'readings': {
            'total': total_readings,
            'last_24h': readings_24h,
            'last_7d': readings_7d,
            'avg_per_hive': total_readings / total_hives if total_hives > 0 else 0
        },
        'alerts': {
            'total': total_alerts,
            'active': active_alerts,
            'critical': critical_alerts,
            'last_24h': alerts_24h,
            'severity_distribution': alert_severity
        }
    })

# ============= System Analytics =============

@api_view(['GET'])
@permission_classes([AllowAny])
def system_analytics(request):
    """
    Get detailed system analytics
    GET /api/admin/analytics/?days=30
    """
    days = int(request.query_params.get('days', 30))
    start_date = timezone.now() - timedelta(days=days)
    
    # Readings over time (daily)
    readings_timeline = []
    for i in range(days):
        day = start_date + timedelta(days=i)
        next_day = day + timedelta(days=1)
        count = SensorData.objects.filter(
            timestamp__gte=day,
            timestamp__lt=next_day
        ).count()
        readings_timeline.append({
            'date': day.date().isoformat(),
            'count': count
        })
    
    # Alerts over time (daily)
    alerts_timeline = []
    for i in range(days):
        day = start_date + timedelta(days=i)
        next_day = day + timedelta(days=1)
        count = Alert.objects.filter(
            created_at__gte=day,
            created_at__lt=next_day
        ).count()
        alerts_timeline.append({
            'date': day.date().isoformat(),
            'count': count
        })
    
    # Average sensor values across all hives
    recent_readings = SensorData.objects.filter(timestamp__gte=start_date)
    avg_values = recent_readings.aggregate(
        avg_temperature=Avg('temperature'),
        avg_humidity=Avg('humidity'),
        avg_weight=Avg('weight'),
        avg_co2=Avg('co2'),
        avg_vibration=Avg('vibration')
    )
    
    # Most active hives (by reading count)
    top_hives = Hive.objects.annotate(
        reading_count=Count('readings', filter=Q(readings__timestamp__gte=start_date))
    ).order_by('-reading_count')[:10]
    
    top_hives_data = [{
        'hive_id': h.hive_id,
        'name': h.name,
        'owner': h.owner.username,
        'reading_count': h.reading_count
    } for h in top_hives]
    
    # Hives with most alerts
    hives_with_alerts = Hive.objects.annotate(
        alert_count=Count('alerts', filter=Q(alerts__created_at__gte=start_date))
    ).filter(alert_count__gt=0).order_by('-alert_count')[:10]
    
    hives_with_alerts_data = [{
        'hive_id': h.hive_id,
        'name': h.name,
        'owner': h.owner.username,
        'alert_count': h.alert_count
    } for h in hives_with_alerts]
    
    return Response({
        'period_days': days,
        'start_date': start_date.date(),
        'readings_timeline': readings_timeline,
        'alerts_timeline': alerts_timeline,
        'average_sensor_values': avg_values,
        'top_active_hives': top_hives_data,
        'hives_with_most_alerts': hives_with_alerts_data
    })

# ============= User Management =============

class AdminUserViewSet(viewsets.ModelViewSet):
    """
    Admin user management endpoints
    GET    /api/admin/users/          - List all users
    POST   /api/admin/users/          - Create user
    GET    /api/admin/users/{id}/     - Get user details
    PUT    /api/admin/users/{id}/     - Update user
    DELETE /api/admin/users/{id}/     - Delete user
    GET    /api/admin/users/{id}/hives/ - Get user's hives
    POST   /api/admin/users/{id}/deactivate/ - Deactivate user
    POST   /api/admin/users/{id}/activate/ - Activate user
    """
    serializer_class = UserSerializer
    queryset = User.objects.all()
    
    def get_queryset(self):
        queryset = User.objects.all()
        
        # Filters
        wilaya = self.request.query_params.get('wilaya', None)
        is_active = self.request.query_params.get('is_active', None)
        is_staff = self.request.query_params.get('is_staff', None)
        
        if wilaya:
            queryset = queryset.filter(wilaya_code=wilaya)
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active.lower() == 'true')
        if is_staff is not None:
            queryset = queryset.filter(is_staff=is_staff.lower() == 'true')
        
        return queryset.order_by('-date_joined')
    
    @action(detail=True, methods=['get'])
    def hives(self, request, pk=None):
        """Get all hives for a specific user"""
        user = self.get_object()
        hives = user.hives.all()
        serializer = HiveSerializer(hives, many=True)
        return Response({
            'user': UserSerializer(user).data,
            'hives_count': hives.count(),
            'hives': serializer.data
        })
    
    @action(detail=True, methods=['post'])
    def deactivate(self, request, pk=None):
        """Deactivate a user"""
        user = self.get_object()
        user.is_active = False
        user.save()
        return Response({
            'message': f'User {user.username} deactivated',
            'user': UserSerializer(user).data
        })
    
    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        """Activate a user"""
        user = self.get_object()
        user.is_active = True
        user.save()
        return Response({
            'message': f'User {user.username} activated',
            'user': UserSerializer(user).data
        })
    
    @action(detail=True, methods=['get'])
    def statistics(self, request, pk=None):
        """Get statistics for a specific user"""
        user = self.get_object()
        
        hives = user.hives.all()
        active_hives = hives.filter(is_active=True)
        
        total_readings = SensorData.objects.filter(hive__owner=user).count()
        active_alerts = Alert.objects.filter(
            hive__owner=user,
            is_active=True
        ).count()
        
        return Response({
            'user': UserSerializer(user).data,
            'hives': {
                'total': hives.count(),
                'active': active_hives.count()
            },
            'readings': {
                'total': total_readings
            },
            'alerts': {
                'active': active_alerts
            }
        })

# ============= Hive Management (Admin) =============

from django.utils import timezone
from django.db.models import Q, Avg, Min, Max
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from datetime import timedelta
from .models import Hive, User
from .serializers import HiveSerializer, HiveCreateSerializer


class AdminHiveViewSet(viewsets.ModelViewSet):
    """
    Admin hive management endpoints
    GET    /api/admin/hives/                  - List all hives
    POST   /api/admin/hives/                  - Create hive
    GET    /api/admin/hives/{id}/             - Get hive details
    PUT    /api/admin/hives/{id}/             - Update hive
    DELETE /api/admin/hives/{id}/             - Delete hive
    POST   /api/admin/hives/{id}/assign/      - Assign to user
    POST   /api/admin/hives/{id}/activate/    - Activate hive
    POST   /api/admin/hives/{id}/deactivate/  - Deactivate hive
    GET    /api/admin/hives/{id}/full_stats/  - Full statistics
    GET    /api/admin/hives/user/{user_id}/   - Get hives of a specific user
    """
    queryset = Hive.objects.all()

    def get_serializer_class(self):
        if self.action == 'create':
            return HiveCreateSerializer
        return HiveSerializer

    def get_queryset(self):
        queryset = Hive.objects.all()
        
        # Filters
        owner = self.request.query_params.get('owner', None)
        is_active = self.request.query_params.get('is_active', None)
        status_param = self.request.query_params.get('status', None)
        wilaya = self.request.query_params.get('wilaya', None)
        
        if owner:
            queryset = queryset.filter(owner_id=owner)
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active.lower() == 'true')
        if wilaya:
            queryset = queryset.filter(owner__wilaya_code=wilaya)
        
        # Status filter (online/offline/idle)
        if status_param:
            now = timezone.now()
            if status_param == 'online':
                queryset = queryset.filter(last_reading_at__gte=now - timedelta(minutes=5))
            elif status_param == 'offline':
                queryset = queryset.filter(
                    Q(last_reading_at__lt=now - timedelta(hours=1)) |
                    Q(last_reading_at__isnull=True)
                )
            elif status_param == 'idle':
                queryset = queryset.filter(
                    last_reading_at__gte=now - timedelta(hours=1),
                    last_reading_at__lt=now - timedelta(minutes=5)
                )
        
        return queryset.order_by('-created_at')

    @action(detail=True, methods=['post'])
    def assign(self, request, pk=None):
        """Assign hive to a different user"""
        hive = self.get_object()
        user_id = request.data.get('user_id')
        
        if not user_id:
            return Response({'error': 'user_id is required'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            user = User.objects.get(id=user_id)
            hive.owner = user
            hive.save()
            return Response({
                'message': f'Hive {hive.hive_id} assigned to {user.username}',
                'hive': HiveSerializer(hive).data
            })
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        """Activate hive"""
        hive = self.get_object()
        hive.is_active = True
        hive.save()
        return Response({
            'message': f'Hive {hive.hive_id} activated',
            'hive': HiveSerializer(hive).data
        })

    @action(detail=True, methods=['post'])
    def deactivate(self, request, pk=None):
        """Deactivate hive"""
        hive = self.get_object()
        hive.is_active = False
        hive.save()
        return Response({
            'message': f'Hive {hive.hive_id} deactivated',
            'hive': HiveSerializer(hive).data
        })

    @action(detail=True, methods=['get'])
    def full_stats(self, request, pk=None):
        """Get comprehensive statistics for a hive"""
        hive = self.get_object()
        days = int(request.query_params.get('days', 30))
        start_date = timezone.now() - timedelta(days=days)
        readings = hive.readings.filter(timestamp__gte=start_date)
        
        if readings.exists():
            stats = {
                'temperature': {
                    'avg': readings.aggregate(Avg('temperature'))['temperature__avg'],
                    'min': readings.aggregate(Min('temperature'))['temperature__min'],
                    'max': readings.aggregate(Max('temperature'))['temperature__max'],
                },
                'humidity': {
                    'avg': readings.aggregate(Avg('humidity'))['humidity__avg'],
                    'min': readings.aggregate(Min('humidity'))['humidity__min'],
                    'max': readings.aggregate(Max('humidity'))['humidity__max'],
                },
                'weight': {
                    'avg': readings.aggregate(Avg('weight'))['weight__avg'],
                    'min': readings.aggregate(Min('weight'))['weight__min'],
                    'max': readings.aggregate(Max('weight'))['weight__max'],
                    'change': None
                },
                'co2': {
                    'avg': readings.aggregate(Avg('co2'))['co2__avg'],
                    'min': readings.aggregate(Min('co2'))['co2__min'],
                    'max': readings.aggregate(Max('co2'))['co2__max'],
                },
                'vibration': {
                    'avg': readings.aggregate(Avg('vibration'))['vibration__avg'],
                    'min': readings.aggregate(Min('vibration'))['vibration__min'],
                    'max': readings.aggregate(Max('vibration'))['vibration__max'],
                }
            }
            first_reading = readings.order_by('timestamp').first()
            last_reading = readings.order_by('timestamp').last()
            if first_reading and last_reading:
                stats['weight']['change'] = last_reading.weight - first_reading.weight
        else:
            stats = None
        
        alerts = hive.alerts.filter(created_at__gte=start_date)
        return Response({
            'hive': HiveSerializer(hive).data,
            'period_days': days,
            'readings': {
                'count': readings.count(),
                'statistics': stats
            },
            'alerts': {
                'total': alerts.count(),
                'active': alerts.filter(is_active=True).count(),
                'by_severity': {
                    'critical': alerts.filter(severity='critical').count(),
                    'warning': alerts.filter(severity='warning').count(),
                    'info': alerts.filter(severity='info').count(),
                }
            }
        })

    @action(detail=False, methods=['get'], url_path='user/(?P<user_id>[^/.]+)')
    def user_hives(self, request, user_id=None):
        """Return all hives for a specific user with optional filters"""
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=404)

        hives = Hive.objects.filter(owner=user)
        
        # Apply optional filters like in get_queryset
        is_active = request.query_params.get('is_active', None)
        status_param = request.query_params.get('status', None)
        wilaya = request.query_params.get('wilaya', None)

        if is_active is not None:
            hives = hives.filter(is_active=is_active.lower() == 'true')
        if wilaya:
            hives = hives.filter(owner__wilaya_code=wilaya)
        if status_param:
            now = timezone.now()
            if status_param == 'online':
                hives = hives.filter(last_reading_at__gte=now - timedelta(minutes=5))
            elif status_param == 'offline':
                hives = hives.filter(
                    Q(last_reading_at__lt=now - timedelta(hours=1)) |
                    Q(last_reading_at__isnull=True)
                )
            elif status_param == 'idle':
                hives = hives.filter(
                    last_reading_at__gte=now - timedelta(hours=1),
                    last_reading_at__lt=now - timedelta(minutes=5)
                )

        serializer = self.get_serializer(hives, many=True)
        return Response(serializer.data)

# ============= Alert Management (Admin) =============

class AdminAlertViewSet(viewsets.ModelViewSet):
    """
    Admin alert management
    GET    /api/admin/alerts/                  - List all alerts
    GET    /api/admin/alerts/{id}/             - Get alert details
    POST   /api/admin/alerts/{id}/resolve/     - Resolve alert
    POST   /api/admin/alerts/bulk_resolve/     - Resolve multiple alerts
    DELETE /api/admin/alerts/{id}/             - Delete alert
    """
    serializer_class = AlertSerializer
    queryset = Alert.objects.all()
    
    def get_queryset(self):
        queryset = Alert.objects.all()
        
        # Filters
        hive_id = self.request.query_params.get('hive', None)
        severity = self.request.query_params.get('severity', None)
        is_active = self.request.query_params.get('is_active', None)
        alert_type = self.request.query_params.get('type', None)
        
        if hive_id:
            queryset = queryset.filter(hive_id=hive_id)
        if severity:
            queryset = queryset.filter(severity=severity)
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active.lower() == 'true')
        if alert_type:
            queryset = queryset.filter(alert_type=alert_type)
        
        return queryset.order_by('-created_at')
    
    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        """Resolve an alert"""
        alert = self.get_object()
        alert.resolve()
        return Response({
            'message': 'Alert resolved',
            'alert': AlertSerializer(alert).data
        })
    
    @action(detail=False, methods=['post'])
    def bulk_resolve(self, request):
        """Resolve multiple alerts"""
        alert_ids = request.data.get('alert_ids', [])
        
        if not alert_ids:
            return Response(
                {'error': 'alert_ids is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        alerts = Alert.objects.filter(id__in=alert_ids)
        count = 0
        for alert in alerts:
            alert.resolve()
            count += 1
        
        return Response({
            'message': f'{count} alert(s) resolved',
            'count': count
        })

# ============= Reports =============

@api_view(['GET'])
@permission_classes([AllowAny])
def generate_report(request):
    """
    Generate comprehensive system report
    GET /api/admin/reports/system/?start_date=2025-01-01&end_date=2025-01-31
    """
    start_date = request.query_params.get('start_date')
    end_date = request.query_params.get('end_date')
    
    if start_date:
        start_date = timezone.datetime.fromisoformat(start_date)
    else:
        start_date = timezone.now() - timedelta(days=30)
    
    if end_date:
        end_date = timezone.datetime.fromisoformat(end_date)
    else:
        end_date = timezone.now()
    
    # Readings in period
    readings = SensorData.objects.filter(
        timestamp__gte=start_date,
        timestamp__lte=end_date
    )
    
    # Alerts in period
    alerts = Alert.objects.filter(
        created_at__gte=start_date,
        created_at__lte=end_date
    )
    
    # Users activity
    active_users = User.objects.filter(
        hives__readings__timestamp__gte=start_date
    ).distinct().count()
    
    return Response({
        'report_period': {
            'start': start_date,
            'end': end_date,
            'days': (end_date - start_date).days
        },
        'summary': {
            'total_readings': readings.count(),
            'total_alerts': alerts.count(),
            'active_users': active_users,
            'active_hives': Hive.objects.filter(
                readings__timestamp__gte=start_date
            ).distinct().count()
        },
        'readings_by_sensor': {
            'temperature': readings.aggregate(Avg('temperature')),
            'humidity': readings.aggregate(Avg('humidity')),
            'weight': readings.aggregate(Avg('weight')),
            'co2': readings.aggregate(Avg('co2')),
            'vibration': readings.aggregate(Avg('vibration'))
        },
        'alerts_by_severity': {
            'critical': alerts.filter(severity='critical').count(),
            'warning': alerts.filter(severity='warning').count(),
            'info': alerts.filter(severity='info').count()
        },
        'alerts_by_type': {
            'temperature': alerts.filter(alert_type='temperature').count(),
            'humidity': alerts.filter(alert_type='humidity').count(),
            'weight': alerts.filter(alert_type='weight').count(),
            'co2': alerts.filter(alert_type='co2').count(),
            'vibration': alerts.filter(alert_type='vibration').count()
        }
    })






@api_view(['GET'])
@permission_classes([AllowAny])  
def user_hive_statistics(request):
    """
    Returns all users with their hives and aggregated sensor data
    """
    users_data = []

    for user in User.objects.all():
        hives_data = []

        hives = Hive.objects.filter(owner=user)

        for hive in hives:
            readings = SensorData.objects.filter(hive=hive)

            if readings.exists():
                stats = {
                    'temperature': {
                        'avg': readings.aggregate(Avg('temperature'))['temperature__avg'],
                        'min': readings.aggregate(Min('temperature'))['temperature__min'],
                        'max': readings.aggregate(Max('temperature'))['temperature__max'],
                    },
                    'humidity': {
                        'avg': readings.aggregate(Avg('humidity'))['humidity__avg'],
                        'min': readings.aggregate(Min('humidity'))['humidity__min'],
                        'max': readings.aggregate(Max('humidity'))['humidity__max'],
                    },
                    'weight': {
                        'avg': readings.aggregate(Avg('weight'))['weight__avg'],
                        'min': readings.aggregate(Min('weight'))['weight__min'],
                        'max': readings.aggregate(Max('weight'))['weight__max'],
                    },
                    'co2': {
                        'avg': readings.aggregate(Avg('co2'))['co2__avg'],
                        'min': readings.aggregate(Min('co2'))['co2__min'],
                        'max': readings.aggregate(Max('co2'))['co2__max'],
                    },
                    'vibration': {
                        'avg': readings.aggregate(Avg('vibration'))['vibration__avg'],
                        'min': readings.aggregate(Min('vibration'))['vibration__min'],
                        'max': readings.aggregate(Max('vibration'))['vibration__max'],
                    }
                }
            else:
                stats = None

            hives_data.append({
                'hive': HiveSerializer(hive).data,
                'sensor_stats': stats
            })

        users_data.append({
            'user': UserSerializer(user).data,
            'hives_count': hives.count(),
            'hives': hives_data
        })

    return Response({'users_statistics': users_data})







@api_view(['POST'])
@permission_classes([AllowAny])
def add_hive_for_user(request):
    data = request.data.copy()
    owner_id = data.pop('owner_id', None)  # remove owner_id for serializer

    serializer = HiveCreateSerializer(data=data)
    if serializer.is_valid():
        owner = None
        if owner_id:
            try:
                owner = User.objects.get(id=owner_id)
            except User.DoesNotExist:
                return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)
        
        hive = serializer.save(owner=owner)
        return Response(HiveSerializer(hive).data, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)




class UserAlertViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Get alerts for the logged-in user
    GET /api/alerts/         - list alerts
    GET /api/alerts/{id}/    - get details of a specific alert
    """
    serializer_class = AlertSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        queryset = Alert.objects.filter(hive__owner=user)

        # Optional filters
        hive_id = self.request.query_params.get('hive', None)
        severity = self.request.query_params.get('severity', None)
        is_active = self.request.query_params.get('is_active', None)
        alert_type = self.request.query_params.get('type', None)

        if hive_id:
            queryset = queryset.filter(hive__id=hive_id)
        if severity:
            queryset = queryset.filter(severity=severity)
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active.lower() == 'true')
        if alert_type:
            queryset = queryset.filter(alert_type=alert_type)

        return queryset.order_by('-created_at')
    





from rest_framework.views import APIView

class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        # If using JWT blacklist, blacklist the refresh token
        # For simplicity, just respond OK
        return Response({"message": "تم تسجيل الخروج بنجاح"}, status=status.HTTP_200_OK)
