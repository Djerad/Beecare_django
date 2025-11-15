from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView
from .views import LogoutView
from . import views
router = DefaultRouter()    
router.register(r'hives', views.HiveViewSet, basename='hive')
router.register(r'alerts', views.AlertViewSet, basename='alert')
router.register(r'notifications', views.NotificationViewSet, basename='notification')
router.register(r'users', views.AdminUserViewSet, basename='admin-user')
router.register(r'admin/hives', views.AdminHiveViewSet, basename='admin-hive')
router.register(r'admin/alerts', views.AdminAlertViewSet, basename='admin-alert') 
router.register(r'alerts', views.UserAlertViewSet, basename='user-alert') # <- fixed

urlpatterns = [
    # Authentication
    path('auth/register/', views.register, name='register'),
    path('auth/login/', views.login, name='login'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('auth/profile/', views.profile, name='profile'),
    path('auth/profile/update/', views.update_profile, name='update_profile'),
    
    # Sensor data from hardware/simulator
    path('sensor/data/', views.receive_sensor_data, name='receive_sensor_data'),
    path('dashboard/stats/', views.admin_dashboard_stats, name='admin-dashboard-stats'),
    
    # Analytics
    path('analytics/', views.system_analytics, name='admin-analytics'),
    
    # Reports
    path('reports/system/', views.generate_report, name='admin-report-system'),
    path('admin/hive-stats/', views.user_hive_statistics, name='user-hive-stats'),
    path('admin/hives/add/', views.add_hive_for_user, name='add_hive_for_user'),
    path('api/auth/logout/', LogoutView.as_view(), name='logout'),
    
    # Include router URLs
    path('', include(router.urls)),
]
