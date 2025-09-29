from django.db.models import Count, Sum, Avg, Q
from rest_framework.views import APIView
from rest_framework.response import Response
from datetime import datetime, timedelta

class SalesForceBIAnalytics(APIView):
    """BI geral para sistema de vendas (Salesforce-like)"""
    
    def get(self, request):
        from ..models.leads import Lead
        from ..models.opportunities import Opportunity
        from ..models.accounts import Account
        
        
        total_leads = Lead.objects.count()
        total_opportunities = Opportunity.objects.count()
        total_accounts = Account.objects.count()
        
        
        sales_funnel = self.calculate_sales_funnel()
        
        
        lead_conversion_rate = self.calculate_lead_conversion_rate()
        
        
        sales_performance = self.calculate_sales_performance()
        
        
        pipeline_analysis = Opportunity.objects.aggregate(
            total_pipeline=Sum('amount'),
            weighted_pipeline=Sum(models.F('amount') * models.F('probability') / 100.0),
            avg_deal_size=Avg('amount')
        )
        
        
        industry_analysis = Opportunity.objects.values(
            'account__industry'
        ).annotate(
            total_opportunities=Count('id'),
            total_amount=Sum('amount'),
            win_rate=self.calculate_win_rate_by_industry()
        ).order_by('-total_amount')
        
        return Response({
            'sector': 'sales_force',
            'metrics': {
                'total_leads': total_leads,
                'total_opportunities': total_opportunities,
                'total_accounts': total_accounts,
                'total_pipeline': float(pipeline_analysis['total_pipeline'] or 0),
                'weighted_pipeline': float(pipeline_analysis['weighted_pipeline'] or 0),
                'average_deal_size': float(pipeline_analysis['avg_deal_size'] or 0),
            },
            'analysis': {
                'sales_funnel': sales_funnel,
                'lead_conversion_rate': lead_conversion_rate,
                'sales_performance': sales_performance,
                'industry_analysis': list(industry_analysis),
            }
        })
    
    def calculate_sales_funnel(self):
        
        from ..models.leads import Lead
        from ..models.opportunities import Opportunity
        
        funnel = {
            'leads': Lead.objects.count(),
            'qualified_leads': Lead.objects.filter(status='qualified').count(),
            'opportunities': Opportunity.objects.count(),
            'proposal_stage': Opportunity.objects.filter(stage='proposal').count(),
            'negotiation_stage': Opportunity.objects.filter(stage='negotiation').count(),
            'closed_won': Opportunity.objects.filter(stage='closed_won').count(),
        }
        
        
        funnel['conversion_rates'] = {
            'lead_to_qualified': (funnel['qualified_leads'] / funnel['leads'] * 100) if funnel['leads'] > 0 else 0,
            'qualified_to_opportunity': (funnel['opportunities'] / funnel['qualified_leads'] * 100) if funnel['qualified_leads'] > 0 else 0,
            'opportunity_to_win': (funnel['closed_won'] / funnel['opportunities'] * 100) if funnel['opportunities'] > 0 else 0,
        }
        
        return funnel
    
    def calculate_lead_conversion_rate(self):
        """Calcula taxa de conversão de leads para oportunidades"""
        from ..models.leads import Lead
        from ..models.opportunities import Opportunity
        
        converted_leads = Lead.objects.filter(
            Q(status='closed_won') | 
            Q(opportunity__isnull=False)
        ).count()
        
        total_leads = Lead.objects.count()
        
        return (converted_leads / total_leads * 100) if total_leads > 0 else 0
    
    def calculate_sales_performance(self):
        """Calcula performance da equipe de vendas"""
        from ..models.opportunities import Opportunity
        from django.contrib.auth import get_user_model
        
        User = get_user_model()
        
        performance_data = []
        sales_users = User.objects.filter(user_type='sales')
        
        for user in sales_users:
            user_opportunities = Opportunity.objects.filter(owner=user)
            won_opportunities = user_opportunities.filter(stage='closed_won')
            
            performance_data.append({
                'salesperson': user.get_full_name() or user.username,
                'total_opportunities': user_opportunities.count(),
                'won_opportunities': won_opportunities.count(),
                'win_rate': (won_opportunities.count() / user_opportunities.count() * 100) if user_opportunities.count() > 0 else 0,
                'total_amount': float(user_opportunities.aggregate(Sum('amount'))['amount__sum'] or 0),
                'won_amount': float(won_opportunities.aggregate(Sum('amount'))['amount__sum'] or 0),
            })
        
        return sorted(performance_data, key=lambda x: x['won_amount'], reverse=True)