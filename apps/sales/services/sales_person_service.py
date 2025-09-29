from django.db import connection
from datetime import datetime, timedelta
from decimal import Decimal

class SalesPersonService:
    """Service for sales person data processing using native SQL queries"""
    
    def __init__(self, organization_id):
        self.organization_id = organization_id
    
    def get_salesperson_detailed_metrics(self, sales_person_id, days=90):
        """Get detailed metrics for a salesperson using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                WITH activity_analysis AS (
                    SELECT 
                        activity_type,
                        COUNT(*) as activity_count,
                        COALESCE(SUM(duration), 0) as total_duration,
                        ROUND(AVG(duration), 2) as avg_duration,
                        ROUND(
                            (COUNT(*) * 100.0 / SUM(COUNT(*)) OVER ()),
                            2
                        ) as percentage
                    FROM public.activities
                    WHERE sales_person_id = %s
                    AND organization_id = %s
                    AND activity_date >= CURRENT_DATE - INTERVAL '%s days'
                    GROUP BY activity_type
                ),
                lead_analysis AS (
                    SELECT 
                        status,
                        COUNT(*) as lead_count,
                        ROUND(AVG(lead_score), 2) as avg_lead_score,
                        ROUND(
                            (COUNT(*) * 100.0 / SUM(COUNT(*)) OVER ()),
                            2
                        ) as percentage
                    FROM public.leads
                    WHERE assigned_to = %s
                    AND organization_id = %s
                    AND created_at >= CURRENT_DATE - INTERVAL '%s days'
                    GROUP BY status
                ),
                opportunity_analysis AS (
                    SELECT 
                        stage,
                        COUNT(*) as opportunity_count,
                        COALESCE(SUM(amount), 0) as total_amount,
                        ROUND(AVG(amount), 2) as avg_amount,
                        ROUND(AVG(probability), 2) as avg_probability,
                        ROUND(
                            (COUNT(*) * 100.0 / SUM(COUNT(*)) OVER ()),
                            2
                        ) as percentage
                    FROM public.opportunities
                    WHERE sales_person_id = %s
                    AND organization_id = %s
                    AND created_at >= CURRENT_DATE - INTERVAL '%s days'
                    GROUP BY stage
                ),
                monthly_trends AS (
                    SELECT 
                        TO_CHAR(close_date, 'YYYY-MM') as month,
                        COUNT(*) FILTER (WHERE stage = 'closed_won') as won_deals,
                        COALESCE(SUM(amount) FILTER (WHERE stage = 'closed_won'), 0) as monthly_revenue,
                        COUNT(*) as total_opportunities,
                        ROUND(
                            (COUNT(*) FILTER (WHERE stage = 'closed_won') * 100.0 / NULLIF(COUNT(*), 0)),
                            2
                        ) as monthly_win_rate
                    FROM public.opportunities
                    WHERE sales_person_id = %s
                    AND organization_id = %s
                    AND close_date >= CURRENT_DATE - INTERVAL '%s days'
                    GROUP BY TO_CHAR(close_date, 'YYYY-MM')
                    ORDER BY month DESC
                ),
                commission_analysis AS (
                    SELECT 
                        COUNT(*) as total_commissions,
                        COALESCE(SUM(commission_amount), 0) as total_commission_amount,
                        COALESCE(SUM(commission_amount) FILTER (WHERE paid = true), 0) as paid_commissions,
                        COALESCE(SUM(commission_amount) FILTER (WHERE paid = false), 0) as unpaid_commissions,
                        ROUND(AVG(commission_rate), 2) as avg_commission_rate
                    FROM public.commissions
                    WHERE sales_person_id = %s
                    AND organization_id = %s
                    AND period >= CURRENT_DATE - INTERVAL '%s days'
                )
                SELECT 
                    -- Activity analysis
                    (SELECT JSON_AGG(ROW_TO_JSON(activity_analysis)) FROM activity_analysis) as activity_breakdown,
                    
                    -- Lead analysis
                    (SELECT JSON_AGG(ROW_TO_JSON(lead_analysis)) FROM lead_analysis) as lead_breakdown,
                    
                    -- Opportunity analysis
                    (SELECT JSON_AGG(ROW_TO_JSON(opportunity_analysis)) FROM opportunity_analysis) as opportunity_breakdown,
                    
                    -- Monthly trends
                    (SELECT JSON_AGG(ROW_TO_JSON(monthly_trends)) FROM monthly_trends) as monthly_trends,
                    
                    -- Commission analysis
                    (SELECT ROW_TO_JSON(commission_analysis) FROM commission_analysis) as commission_summary
            """, [
                sales_person_id, self.organization_id, days,
                sales_person_id, self.organization_id, days,
                sales_person_id, self.organization_id, days,
                sales_person_id, self.organization_id, days,
                sales_person_id, self.organization_id, days
            ])
            
            row = cursor.fetchone()
            return {
                'activity_breakdown': row[0] if row[0] else [],
                'lead_breakdown': row[1] if row[1] else [],
                'opportunity_breakdown': row[2] if row[2] else [],
                'monthly_trends': row[3] if row[3] else [],
                'commission_summary': row[4] if row[4] else {}
            }
    
    def calculate_salesperson_quotas(self, period='monthly'):
        """Calculate and update salesperson quotas using native SQL"""
        with connection.cursor() as cursor:
            if period == 'monthly':
                start_date = datetime.now().replace(day=1)
                end_date = (start_date + timedelta(days=32)).replace(day=1) - timedelta(days=1)
            else:  
                current_month = datetime.now().month
                quarter_start_month = ((current_month - 1) // 3) * 3 + 1
                start_date = datetime.now().replace(month=quarter_start_month, day=1)
                end_date = (start_date + timedelta(days=95)).replace(day=1) - timedelta(days=1)
            
            cursor.execute("""
                WITH quota_calculations AS (
                    SELECT 
                        sp.id as sales_person_id,
                        -- Base quota calculation (you can customize this logic)
                        CASE 
                            WHEN sp.quota > 0 THEN sp.quota
                            ELSE COALESCE(
                                AVG(o.amount) FILTER (WHERE o.stage = 'closed_won' AND o.close_date >= CURRENT_DATE - INTERVAL '6 months'),
                                10000
                            ) * 1.1  -- 10% increase from historical average
                        END as calculated_quota,
                        
                        -- Performance factors
                        COUNT(o.id) FILTER (WHERE o.stage = 'closed_won' AND o.close_date >= CURRENT_DATE - INTERVAL '3 months') as recent_wins,
                        COALESCE(AVG(o.amount) FILTER (WHERE o.stage = 'closed_won' AND o.close_date >= CURRENT_DATE - INTERVAL '3 months'), 0) as recent_avg_deal_size,
                        
                        -- Activity level factor
                        COUNT(a.id) FILTER (WHERE a.activity_date >= CURRENT_DATE - INTERVAL '30 days') as recent_activities
                        
                    FROM public.sales_persons sp
                    LEFT JOIN public.opportunities o ON sp.id = o.sales_person_id
                    LEFT JOIN public.activities a ON sp.id = a.sales_person_id
                    WHERE sp.organization_id = %s
                    GROUP BY sp.id, sp.quota
                )
                SELECT 
                    sales_person_id,
                    calculated_quota,
                    recent_wins,
                    recent_avg_deal_size,
                    recent_activities,
                    CASE 
                        WHEN recent_activities > 50 AND recent_wins > 5 THEN calculated_quota * 1.2
                        WHEN recent_activities > 30 AND recent_wins > 3 THEN calculated_quota * 1.1
                        WHEN recent_activities < 10 THEN calculated_quota * 0.8
                        ELSE calculated_quota
                    END as adjusted_quota
                FROM quota_calculations
                ORDER BY adjusted_quota DESC
            """, [self.organization_id])
            
            columns = [col[0] for col in cursor.description]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]
    
    def get_salesperson_ranking(self, metric='revenue', days=90):
        """Rank salespeople based on various metrics using native SQL"""
        with connection.cursor() as cursor:
            metric_columns = {
                'revenue': "COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0)",
                'activities': 'COUNT(DISTINCT a.id)',
                'win_rate': "ROUND((COUNT(DISTINCT o.id) FILTER (WHERE o.stage = 'closed_won') * 100.0 / NULLIF(COUNT(DISTINCT o.id), 0)), 2)",
                'deals': "COUNT(DISTINCT o.id) FILTER (WHERE o.stage = 'closed_won')",
                'quota_achievement': "ROUND((COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) * 100.0 / NULLIF(sp.quota, 0)), 2)"
            }
            
            query = f"""
                SELECT 
                    sp.id as sales_person_id,
                    sp.user_id,
                    {metric_columns[metric]} as metric_value,
                    
                    -- Additional metrics for context
                    COUNT(DISTINCT o.id) FILTER (WHERE o.stage = 'closed_won') as won_deals,
                    COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) as total_revenue,
                    COUNT(DISTINCT a.id) as total_activities,
                    sp.quota,
                    ROUND(
                        (COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) * 100.0 / NULLIF(sp.quota, 0)),
                        2
                    ) as quota_achievement_rate,
                    
                    -- Rank
                    RANK() OVER (ORDER BY {metric_columns[metric]} DESC) as rank_position
                    
                FROM public.sales_persons sp
                LEFT JOIN public.opportunities o ON sp.id = o.sales_person_id
                LEFT JOIN public.activities a ON sp.id = a.sales_person_id
                WHERE sp.organization_id = %s
                AND (o.close_date >= CURRENT_DATE - INTERVAL '%s days' OR o.close_date IS NULL)
                AND (a.activity_date >= CURRENT_DATE - INTERVAL '%s days' OR a.activity_date IS NULL)
                GROUP BY sp.id, sp.user_id, sp.quota
                ORDER BY metric_value DESC
            """
            
            cursor.execute(query, [self.organization_id, days, days])
            
            columns = [col[0] for col in cursor.description]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]