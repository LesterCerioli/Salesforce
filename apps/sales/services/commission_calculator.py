from django.db import connection
from datetime import datetime, timedelta
from decimal import Decimal

class CommissionCalculatorService:
    """Service for commission calculations using native SQL queries"""
    
    def __init__(self, organization_id):
        self.organization_id = organization_id
    
    def process_monthly_commissions(self, period=None):
        """Process monthly commissions using native SQL"""
        if not period:
            period = (datetime.now().replace(day=1) - timedelta(days=1)).replace(day=1)
        
        with connection.cursor() as cursor:
            cursor.execute("""
                WITH won_opportunities AS (
                    SELECT 
                        o.id as opportunity_id,
                        o.sales_person_id,
                        o.amount as sale_amount,
                        sp.commission_rate,
                        o.amount * sp.commission_rate / 100.0 as commission_amount,
                        DATE_TRUNC('month', o.close_date) as period
                    FROM public.opportunities o
                    JOIN public.sales_persons sp ON o.sales_person_id = sp.id
                    WHERE o.organization_id = %s
                    AND o.stage = 'closed_won'
                    AND DATE_TRUNC('month', o.close_date) = %s
                    AND NOT EXISTS (
                        SELECT 1 FROM public.commissions c 
                        WHERE c.opportunity_id = o.id
                    )
                )
                INSERT INTO public.commissions (
                    organization_id, sales_person_id, opportunity_id, 
                    sale_amount, commission_rate, commission_amount, period
                )
                SELECT 
                    %s, sales_person_id, opportunity_id,
                    sale_amount, commission_rate, commission_amount, period
                FROM won_opportunities
                RETURNING id, commission_amount
            """, [self.organization_id, period, self.organization_id])
            
            results = cursor.fetchall()
            return {
                'period': period,
                'commissions_created': len(results),
                'total_commission_amount': sum(float(row[1]) for row in results)
            }
    
    def generate_commission_report(self, period=None):
        """Generate commission report using native SQL"""
        if not period:
            period = datetime.now().replace(day=1)
        
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT 
                    -- Summary metrics
                    COUNT(*) as total_commissions,
                    COALESCE(SUM(commission_amount), 0) as total_commission_amount,
                    COALESCE(SUM(commission_amount) FILTER (WHERE paid = true), 0) as paid_commissions,
                    COALESCE(SUM(commission_amount) FILTER (WHERE paid = false), 0) as unpaid_commissions,
                    
                    -- Salesperson breakdown
                    JSON_AGG(
                        JSON_BUILD_OBJECT(
                            'sales_person_id', sp.id,
                            'sales_person_name', 'Salesperson ' || sp.user_id, -- Replace with actual user name
                            'total_commission', sp_data.total_commission,
                            'paid_commission', sp_data.paid_commission,
                            'unpaid_commission', sp_data.unpaid_commission,
                            'opportunity_count', sp_data.opportunity_count
                        )
                    ) as salesperson_breakdown
                FROM public.commissions c
                JOIN public.sales_persons sp ON c.sales_person_id = sp.id
                JOIN (
                    SELECT 
                        sales_person_id,
                        SUM(commission_amount) as total_commission,
                        SUM(commission_amount) FILTER (WHERE paid = true) as paid_commission,
                        SUM(commission_amount) FILTER (WHERE paid = false) as unpaid_commission,
                        COUNT(*) as opportunity_count
                    FROM public.commissions
                    WHERE organization_id = %s
                    AND period = %s
                    GROUP BY sales_person_id
                ) sp_data ON sp.id = sp_data.sales_person_id
                WHERE c.organization_id = %s
                AND c.period = %s
                GROUP BY sp_data.sales_person_id, sp_data.total_commission, 
                         sp_data.paid_commission, sp_data.unpaid_commission, 
                         sp_data.opportunity_count
            """, [self.organization_id, period, self.organization_id, period])
            
            row = cursor.fetchone()
            return {
                'period': period,
                'summary': {
                    'total_commissions': row[0],
                    'total_commission_amount': float(row[1]),
                    'paid_commissions': float(row[2]),
                    'unpaid_commissions': float(row[3]),
                },
                'salesperson_breakdown': row[4] if row[4] else []
            }
    
    def forecast_commissions(self, sales_person_id, months=3):
        """Forecast future commissions using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                WITH forecast_months AS (
                    SELECT 
                        DATE_TRUNC('month', CURRENT_DATE + (n || ' months')::INTERVAL) as forecast_month
                    FROM generate_series(0, %s - 1) n
                ),
                pipeline_data AS (
                    SELECT 
                        fm.forecast_month,
                        COUNT(o.id) as opportunity_count,
                        COALESCE(SUM(o.amount), 0) as pipeline_value,
                        COALESCE(SUM(o.amount * o.probability / 100.0), 0) as weighted_value,
                        COALESCE(AVG(o.probability), 0) as avg_probability
                    FROM forecast_months fm
                    LEFT JOIN public.opportunities o ON (
                        DATE_TRUNC('month', o.close_date) = fm.forecast_month
                        AND o.sales_person_id = %s
                        AND o.organization_id = %s
                        AND o.stage IN ('proposal', 'negotiation')
                    )
                    GROUP BY fm.forecast_month
                ),
                commission_forecast AS (
                    SELECT 
                        pd.forecast_month,
                        pd.opportunity_count,
                        pd.pipeline_value,
                        pd.weighted_value,
                        pd.avg_probability,
                        (pd.weighted_value * sp.commission_rate / 100.0) as forecasted_commission
                    FROM pipeline_data pd
                    CROSS JOIN public.sales_persons sp
                    WHERE sp.id = %s
                )
                SELECT 
                    TO_CHAR(forecast_month, 'YYYY-MM') as month,
                    opportunity_count,
                    pipeline_value,
                    weighted_value,
                    avg_probability,
                    forecasted_commission
                FROM commission_forecast
                ORDER BY forecast_month
            """, [months, sales_person_id, self.organization_id, sales_person_id])
            
            columns = [col[0] for col in cursor.description]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]