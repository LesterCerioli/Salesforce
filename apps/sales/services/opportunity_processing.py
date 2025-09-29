from django.db import connection
from datetime import datetime, timedelta
from decimal import Decimal

class OpportunityProcessingService:
    """Service for opportunity processing using native SQL queries"""
    
    def __init__(self, organization_id):
        self.organization_id = organization_id
    
    def get_pipeline_analysis(self):
        """Get comprehensive pipeline analysis using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT 
                    -- Pipeline metrics
                    COUNT(*) as total_opportunities,
                    COALESCE(SUM(amount), 0) as total_pipeline,
                    COALESCE(SUM(amount * probability / 100.0), 0) as weighted_pipeline,
                    COALESCE(AVG(amount), 0) as avg_deal_size,
                    COALESCE(AVG(probability), 0) as avg_probability,
                    
                    -- Stage distribution
                    JSON_AGG(
                        JSON_BUILD_OBJECT(
                            'stage', stage,
                            'count', stage_count,
                            'amount', stage_amount,
                            'weighted_amount', stage_weighted_amount
                        )
                    ) as stage_breakdown
                FROM (
                    SELECT 
                        stage,
                        COUNT(*) as stage_count,
                        COALESCE(SUM(amount), 0) as stage_amount,
                        COALESCE(SUM(amount * probability / 100.0), 0) as stage_weighted_amount
                    FROM public.opportunities
                    WHERE organization_id = %s
                    AND stage NOT IN ('closed_won', 'closed_lost')
                    GROUP BY stage
                ) stage_data,
                (
                    SELECT 
                        COUNT(*) as total_opps,
                        COALESCE(SUM(amount), 0) as total_pipe,
                        COALESCE(SUM(amount * probability / 100.0), 0) as weighted_pipe,
                        COALESCE(AVG(amount), 0) as avg_size,
                        COALESCE(AVG(probability), 0) as avg_prob
                    FROM public.opportunities
                    WHERE organization_id = %s
                    AND stage NOT IN ('closed_won', 'closed_lost')
                ) metrics
            """, [self.organization_id, self.organization_id])
            
            row = cursor.fetchone()
            return {
                'total_opportunities': row[0],
                'total_pipeline': float(row[1]),
                'weighted_pipeline': float(row[2]),
                'avg_deal_size': float(row[3]),
                'avg_probability': float(row[4]),
                'stage_breakdown': row[5] if row[5] else []
            }
    
    def calculate_sales_velocity(self, days=90):
        """Calculate sales velocity metrics using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                WITH won_opportunities AS (
                    SELECT 
                        amount,
                        EXTRACT(EPOCH FROM (close_date - created_at::date)) / 86400 as cycle_days
                    FROM public.opportunities
                    WHERE organization_id = %s
                    AND stage = 'closed_won'
                    AND close_date >= CURRENT_DATE - INTERVAL '%s days'
                ),
                velocity_metrics AS (
                    SELECT 
                        COALESCE(SUM(amount), 0) as total_revenue,
                        COALESCE(AVG(cycle_days), 0) as avg_cycle_days,
                        COUNT(*) as won_count
                    FROM won_opportunities
                ),
                total_opportunities AS (
                    SELECT COUNT(*) as total_count
                    FROM public.opportunities
                    WHERE organization_id = %s
                    AND created_at >= CURRENT_DATE - INTERVAL '%s days'
                )
                SELECT 
                    vm.total_revenue,
                    vm.avg_cycle_days,
                    vm.won_count,
                    tc.total_count,
                    (vm.won_count * 100.0 / NULLIF(tc.total_count, 0)) as win_rate,
                    (vm.total_revenue / %s) as sales_velocity
                FROM velocity_metrics vm, total_opportunities tc
            """, [self.organization_id, days, self.organization_id, days, days])
            
            row = cursor.fetchone()
            return {
                'total_revenue': float(row[0]),
                'avg_cycle_days': float(row[1]),
                'won_opportunities': row[2],
                'total_opportunities': row[3],
                'win_rate': float(row[4]) if row[4] else 0,
                'sales_velocity': float(row[5]) if row[5] else 0,
                'period_days': days
            }
    
    def identify_at_risk_opportunities(self, probability_threshold=30, days_stagnant=14):
        """Identify at-risk opportunities using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT 
                    o.id,
                    o.opportunity_name,
                    o.amount,
                    o.probability,
                    o.stage,
                    o.close_date,
                    EXTRACT(EPOCH FROM (NOW() - o.updated_at)) / 86400 as days_since_update,
                    sp.user_id,
                    CONCAT('Salesperson: ', sp.user_id) as sales_person_info
                FROM public.opportunities o
                JOIN public.sales_persons sp ON o.sales_person_id = sp.id
                WHERE o.organization_id = %s
                AND o.probability <= %s
                AND o.updated_at <= NOW() - INTERVAL '%s days'
                AND o.stage IN ('prospecting', 'qualification', 'needs_analysis', 'value_prop', 'proposal')
                ORDER BY o.amount DESC, o.probability ASC
            """, [self.organization_id, probability_threshold, days_stagnant])
            
            columns = [col[0] for col in cursor.description]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]
    
    def update_opportunity_probabilities(self):
        """Dynamically update opportunity probabilities using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE public.opportunities 
                SET probability = (
                    CASE 
                        WHEN stage = 'prospecting' THEN 10
                        WHEN stage = 'qualification' THEN 30
                        WHEN stage = 'needs_analysis' THEN 40
                        WHEN stage = 'value_prop' THEN 60
                        WHEN stage = 'proposal' THEN 80
                        WHEN stage = 'negotiation' THEN 90
                        WHEN stage = 'closed_won' THEN 100
                        WHEN stage = 'closed_lost' THEN 0
                        ELSE probability
                    END
                ),
                updated_at = NOW()
                WHERE organization_id = %s
                AND stage NOT IN ('closed_won', 'closed_lost')
                AND probability != (
                    CASE 
                        WHEN stage = 'prospecting' THEN 10
                        WHEN stage = 'qualification' THEN 30
                        WHEN stage = 'needs_analysis' THEN 40
                        WHEN stage = 'value_prop' THEN 60
                        WHEN stage = 'proposal' THEN 80
                        WHEN stage = 'negotiation' THEN 90
                        WHEN stage = 'closed_won' THEN 100
                        WHEN stage = 'closed_lost' THEN 0
                        ELSE probability
                    END
                )
            """, [self.organization_id])
            
            return cursor.rowcount