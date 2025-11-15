from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.html import format_html
from .models import User, Hive, SensorData, Alert, Notification

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Custom User Admin"""
    list_display = ['username', 'email', 'wilaya_name', 'hives_count', 'is_staff', 'date_joined']
    list_filter = ['is_staff', 'is_active', 'wilaya_code', 'date_joined']
    search_fields = ['username', 'email', 'wilaya_name']
    
    fieldsets = BaseUserAdmin.fieldsets + (
        ('Wilaya Information', {
            'fields': ('wilaya_code', 'wilaya_name', 'phone')
        }),
    )
    
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('Wilaya Information', {
            'fields': ('email', 'wilaya_code', 'wilaya_name', 'phone')
        }),
    )
    
    def hives_count(self, obj):
        count = obj.hives.filter(is_active=True).count()
        return format_html('<strong>{}</strong>', count)
    hives_count.short_description = 'Hives'

@admin.register(Hive)
class HiveAdmin(admin.ModelAdmin):
    """Hive Admin"""
    list_display = ['hive_id', 'name', 'owner', 'status_badge', 'readings_count', 
                    'active_alerts', 'last_reading_at', 'is_active']
    list_filter = ['is_active', 'created_at', 'owner__wilaya_name']
    search_fields = ['hive_id', 'name', 'owner__username', 'owner__email']
    readonly_fields = ['created_at', 'updated_at', 'last_reading_at', 'status']
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('hive_id', 'name', 'owner', 'is_active')
        }),
        ('Location', {
            'fields': ('latitude', 'longitude'),
            'classes': ('collapse',)
        }),
        ('Status', {
            'fields': ('status', 'created_at', 'updated_at', 'last_reading_at'),
            'classes': ('collapse',)
        }),
    )
    
    def status_badge(self, obj):
        status = obj.status
        colors = {
            'online': 'green',
            'idle': 'orange',
            'offline': 'red',
            'never_connected': 'gray'
        }
        return format_html(
            '<span style="background-color: {}; color: white; padding: 3px 10px; '
            'border-radius: 3px; font-weight: bold;">{}</span>',
            colors.get(status, 'gray'),
            status.replace('_', ' ').upper()
        )
    status_badge.short_description = 'Status'
    
    def readings_count(self, obj):
        return obj.readings.count()
    readings_count.short_description = 'Readings'
    
    def active_alerts(self, obj):
        count = obj.alerts.filter(is_active=True).count()
        if count > 0:
            return format_html('<span style="color: red; font-weight: bold;">⚠ {}</span>', count)
        return format_html('<span style="color: green;">✓ 0</span>')
    active_alerts.short_description = 'Active Alerts'

@admin.register(SensorData)
class SensorDataAdmin(admin.ModelAdmin):
    """Sensor Data Admin"""
    list_display = ['hive', 'temperature_display', 'humidity_display', 'weight_display',
                    'co2_display', 'vibration_display', 'timestamp']
    list_filter = ['hive', 'timestamp']
    search_fields = ['hive__hive_id', 'hive__name']
    date_hierarchy = 'timestamp'
    readonly_fields = ['received_at']
    
    def temperature_display(self, obj):
        return self._colored_value(obj.temperature, 35, 40, '°C')
    temperature_display.short_description = 'Temp'
    
    def humidity_display(self, obj):
        return self._colored_value(obj.humidity, 80, 90, '%')
    humidity_display.short_description = 'Humidity'
    
    def weight_display(self, obj):
        return format_html('<strong>{} kg</strong>', obj.weight)
    weight_display.short_description = 'Weight'
    
    def co2_display(self, obj):
        return self._colored_value(obj.co2, 5000, 8000, 'ppm')
    co2_display.short_description = 'CO2'
    
    def vibration_display(self, obj):
        return self._colored_value(obj.vibration, 0.5, 0.8, '')
    vibration_display.short_description = 'Vibration'
    
    def _colored_value(self, value, warning, critical, unit):
        """Color code value based on thresholds"""
        if value >= critical:
            color = 'red'
        elif value >= warning:
            color = 'orange'
        else:
            color = 'green'
        
        return format_html(
            '<span style="color: {}; font-weight: bold;">{} {}</span>',
            color, value, unit
        )

@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    """Alert Admin"""
    list_display = ['hive', 'alert_type', 'severity_badge', 'value', 'threshold',
                    'is_active', 'notification_sent', 'created_at']
    list_filter = ['alert_type', 'severity', 'is_active', 'notification_sent', 'created_at']
    search_fields = ['hive__hive_id', 'hive__name', 'message']
    readonly_fields = ['created_at', 'resolved_at']
    actions = ['mark_as_resolved', 'mark_as_active']
    
    def severity_badge(self, obj):
        colors = {
            'info': 'blue',
            'warning': 'orange',
            'critical': 'red'
        }
        return format_html(
            '<span style="background-color: {}; color: white; padding: 3px 10px; '
            'border-radius: 3px; font-weight: bold;">{}</span>',
            colors.get(obj.severity, 'gray'),
            obj.severity.upper()
        )
    severity_badge.short_description = 'Severity'
    
    def mark_as_resolved(self, request, queryset):
        for alert in queryset:
            alert.resolve()
        self.message_user(request, f'{queryset.count()} alert(s) resolved.')
    mark_as_resolved.short_description = 'Mark as resolved'
    
    def mark_as_active(self, request, queryset):
        queryset.update(is_active=True, resolved_at=None)
        self.message_user(request, f'{queryset.count()} alert(s) marked as active.')
    mark_as_active.short_description = 'Mark as active'

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    """Notification Admin"""
    list_display = ['user', 'title', 'is_read', 'created_at', 'alert']
    list_filter = ['is_read', 'created_at']
    search_fields = ['user__username', 'title', 'message']
    date_hierarchy = 'created_at'
    actions = ['mark_as_read', 'mark_as_unread']
    
    def mark_as_read(self, request, queryset):
        queryset.update(is_read=True)
        self.message_user(request, f'{queryset.count()} notification(s) marked as read.')
    mark_as_read.short_description = 'Mark as read'
    
    def mark_as_unread(self, request, queryset):
        queryset.update(is_read=False)
        self.message_user(request, f'{queryset.count()} notification(s) marked as unread.')
    mark_as_unread.short_description = 'Mark as unread'







