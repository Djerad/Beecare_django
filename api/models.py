from django.db import models

# Create your models here.
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone

class User(AbstractUser):
    """Custom User model with wilaya field"""
    email = models.EmailField(unique=True)
    wilaya_code = models.CharField(max_length=10)
    wilaya_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20, blank=True)
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']
    
    def __str__(self):
        return f"{self.username} ({self.email})"

class Hive(models.Model):
    """Beehive with unique Hive Board ID"""
    hive_id = models.CharField(max_length=50, unique=True, help_text="e.g., HBX-2938471-A")
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='hives')
    name = models.CharField(max_length=100, blank=True, help_text="Friendly name for the hive")
    
    # Location
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    
    # Status
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_reading_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.hive_id} - {self.owner.username}"
    
    @property
    def status(self):
        """Check if hive is online based on last reading"""
        if not self.last_reading_at:
            return 'never_connected'
        
        time_diff = timezone.now() - self.last_reading_at
        if time_diff.total_seconds() < 300:  # 5 minutes
            return 'online'
        elif time_diff.total_seconds() < 3600:  # 1 hour
            return 'idle'
        else:
            return 'offline'

class SensorData(models.Model):
    """Sensor readings from Hive Board"""
    hive = models.ForeignKey(Hive, on_delete=models.CASCADE, related_name='readings')
    
    # Sensor readings
    temperature = models.FloatField(help_text="Temperature in °C")
    humidity = models.FloatField(help_text="Humidity in %")
    weight = models.FloatField(help_text="Weight in kg")
    co2 = models.FloatField(help_text="CO2 in ppm")
    vibration = models.FloatField(help_text="Vibration level")
    
    # Optional GPS (if different from hive location)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    # Metadata
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)
    received_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['hive', '-timestamp']),
        ]
    
    def __str__(self):
        return f"{self.hive.hive_id} - {self.timestamp}"
    
    def save(self, *args, **kwargs):
        """Update hive's last_reading_at when new data arrives"""
        super().save(*args, **kwargs)
        self.hive.last_reading_at = self.timestamp
        self.hive.save(update_fields=['last_reading_at'])

class Alert(models.Model):  
    """Alerts for critical sensor values"""
    SEVERITY_CHOICES = [
        ('info', 'Info'),
        ('warning', 'Warning'),
        ('critical', 'Critical'),
    ]
    
    ALERT_TYPES = [
        ('temperature', 'Temperature'),
        ('humidity', 'Humidity'),
        ('weight', 'Weight'),
        ('co2', 'CO2'),
        ('vibration', 'Vibration'), 
    ]
    
    hive = models.ForeignKey(Hive, on_delete=models.CASCADE, related_name='alerts')
    alert_type = models.CharField(max_length=20, choices=ALERT_TYPES)
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES)
    message = models.TextField()
    value = models.FloatField()
    threshold = models.FloatField()
    
    # Status
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    
    # Notification status
    notification_sent = models.BooleanField(default=False)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.hive.hive_id} - {self.alert_type} {self.severity}"
    
    def resolve(self):
        """Mark alert as resolved"""
        self.is_active = False
        self.resolved_at = timezone.now()
        self.save()

class Notification(models.Model):
    """User notifications"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    alert = models.ForeignKey(Alert, on_delete=models.CASCADE, null=True, blank=True)
    
    title = models.CharField(max_length=200)
    message = models.TextField()
    
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.user.username} - {self.title}"