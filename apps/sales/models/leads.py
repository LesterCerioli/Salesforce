from django.db import models
from apps.core.models import BusinessAwareModel

class Lead(BusinessAwareModel):
    """Modelo de lead para CRM geral"""
    
    LEAD_SOURCES = (
        ('website', 'Website'),
        ('referral', 'Referral'),
        ('cold_call', 'Cold Call'),
        ('social_media', 'Social Media'),
        ('event', 'Event'),
        ('partner', 'Partner'),
    )
    
    LEAD_STATUS = (
        ('new', 'New'),
        ('contacted', 'Contacted'),
        ('qualified', 'Qualified'),
        ('proposal', 'Proposal Sent'),
        ('negotiation', 'Negotiation'),
        ('closed_won', 'Closed Won'),
        ('closed_lost', 'Closed Lost'),
    )
    
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    company = models.CharField(max_length=200, blank=True)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    source = models.CharField(max_length=20, choices=LEAD_SOURCES, default='website')
    status = models.CharField(max_length=20, choices=LEAD_STATUS, default='new')
    assigned_to = models.ForeignKey('users.CustomUser', on_delete=models.SET_NULL, null=True, blank=True)
    
    
    budget = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    timeline = models.CharField(max_length=50, blank=True)  # e.g., "1-3 months"
    
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'sales_leads'
    
    def __str__(self):
        return f"{self.first_name} {self.last_name} - {self.company}"