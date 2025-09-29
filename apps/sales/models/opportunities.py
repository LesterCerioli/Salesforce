from django.db import models
from apps.core.models import BusinessAwareModel

class Opportunity(BusinessAwareModel):
    """Modelo de oportunidade de vendas geral"""
    
    OPPORTUNITY_STAGES = (
        ('prospecting', 'Prospecting'),
        ('qualification', 'Qualification'),
        ('needs_analysis', 'Needs Analysis'),
        ('value_proposition', 'Value Proposition'),
        ('proposal', 'Proposal/Price Quote'),
        ('negotiation', 'Negotiation/Review'),
        ('closed_won', 'Closed Won'),
        ('closed_lost', 'Closed Lost'),
    )
    
    name = models.CharField(max_length=200)
    account = models.ForeignKey('sales.Account', on_delete=models.CASCADE)
    lead_source = models.CharField(max_length=50, blank=True)
    stage = models.CharField(max_length=30, choices=OPPORTUNITY_STAGES, default='prospecting')
    probability = models.PositiveIntegerField(default=0)  # 0-100%
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    close_date = models.DateField()
    owner = models.ForeignKey('users.CustomUser', on_delete=models.CASCADE)
        
    competitors = models.TextField(blank=True)
    loss_reason = models.TextField(blank=True)  # If closed lost
    
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'sales_opportunities'
        verbose_name_plural = 'Opportunities'
    
    def __str__(self):
        return f"{self.name} - ${self.amount}"