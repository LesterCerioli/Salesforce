from django.db import connection
from datetime import datetime, timedelta

class PerformanceAnalyzerService:
    """Service for performance analysis using native SQL queries"""
    
    def __init__(self, organization_id):
        self.organization_id = organization_id
    
    def get_salesperson_performance_dashboard(self, sales_person_id, days=90):
        """Get salesperson performance dashboard using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                WITH activity_metrics AS (
                    SELECT 
                        COUNT(*) as total_activities,
                        COUNT(*) FILTER (WHERE activity_type = 'call') as calls,
                        COUNT(*) FILTER (WHERE activity_type = 'meeting') as meetings,
                        COUNT(*) FILTER (WHERE activity_type = 'email') as emails,
                        COUNT(*) FILTER (WHERE activity_type = 'demo') as demos,
                        COALESCE(SUM(duration), 0) as total_duration
                    FROM public.activities
                    WHERE sales_person_id = %s
                    AND organization_id = %s
                    AND activity_date >= CURRENT_DATE - INTERVAL '%s days'
                ),
                lead_metrics AS (
                    SELECT 
                        COUNT(*) as total_leads,
                        COUNT(*) FILTER (WHERE status = 'converted') as converted_leads,
                        ROUND(
                            (COUNT(*) FILTER (WHERE status IN ('contacted', 'qualified', 'converted')) * 100.0 / NULLIF(COUNT(*), 0)),
                            2
                        ) as contact_rate
                    FROM public.leads
                    WHERE assigned_to = %s
                    AND organization_id = %s
                    AND created_at >= CURRENT_DATE - INTERVAL '%s days'
                ),
                opportunity_metrics AS (
                    SELECT 
                        COUNT(*) as total_opportunities,
                        COUNT(*) FILTER (WHERE stage = 'closed_won') as won_opportunities,
                        COUNT(*) FILTER (WHERE stage = 'closed_lost') as lost_opportunities,
                        COALESCE(SUM(amount) FILTER (WHERE stage = 'closed_won'), 0) as total_revenue,
                        ROUND(
                            (COUNT(*) FILTER (WHERE stage = 'closed_won') * 100.0 / NULLIF(COUNT(*), 0)),
                            2
                        ) as win_rate
                    FROM public.opportunities
                    WHERE sales_person_id = %s
                    AND organization_id = %s
                    AND created_at >= CURRENT_DATE - INTERVAL '%s days'
                ),
                quota_achievement AS (
                    SELECT 
                        sp.quota,
                        COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won' AND o.close_date >= CURRENT_DATE - INTERVAL '%s days'), 0) as actual_revenue,
                        ROUND(
                            (COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won' AND o.close_date >= CURRENT_DATE - INTERVAL '%s days'), 0) * 100.0 / NULLIF(sp.quota, 0)),
                            2
                        ) as achievement_percentage
                    FROM public.sales_persons sp
                    LEFT JOIN public.opportunities o ON sp.id = o.sales_person_id
                    WHERE sp.id = %s
                    AND sp.organization_id = %s
                    GROUP BY sp.quota
                )
                SELECT 
                    am.total_activities,
                    am.calls,
                    am.meetings,
                    am.emails,
                    am.demos,
                    am.total_duration,
                    lm.total_leads,
                    lm.converted_leads,
                    lm.contact_rate,
                    om.total_opportunities,
                    om.won_opportunities,
                    om.lost_opportunities,
                    om.total_revenue,
                    om.win_rate,
                    qa.quota,
                    qa.actual_revenue,
                    qa.achievement_percentage
                FROM activity_metrics am, lead_metrics lm, opportunity_metrics om, quota_achievement qa
            """, [
                sales_person_id, self.organization_id, days,
                sales_person_id, self.organization_id, days,
                sales_person_id, self.organization_id, days,
                days, days, sales_person_id, self.organization_id
            ])
            
            row = cursor.fetchone()
            return {
                'period_days': days,
                'activity_metrics': {
                    'total_activities': row[0],
                    'calls': row[1],
                    'meetings': row[2],
                    'emails': row[3],
                    'demos': row[4],
                    'total_duration': row[5],
                },
                'lead_metrics': {
                    'total_leads': row[6],
                    'converted_leads': row[7],
                    'contact_rate': float(row[8]) if row[8] else 0,
                },
                'opportunity_metrics': {
                    'total_opportunities': row[9],
                    'won_opportunities': row[10],
                    'lost_opportunities': row[11],
                    'total_revenue': float(row[12]),
                    'win_rate': float(row[13]) if row[13] else 0,
                },
                'quota_achievement': {
                    'quota': float(row[14]),
                    'actual_revenue': float(row[15]),
                    'achievement_percentage': float(row[16]) if row[16] else 0,
                    'quota_gap': float(row[14] - row[15]),
                }
            }
    
    def get_team_performance_comparison(self, team_id, days=90):
        """Compare team performance using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT 
                    sp.id as sales_person_id,
                    sp.user_id,
                    COUNT(DISTINCT o.id) as total_opportunities,
                    COUNT(DISTINCT o.id) FILTER (WHERE o.stage = 'closed_won') as won_opportunities,
                    COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) as total_revenue,
                    ROUND(
                        (COUNT(DISTINCT o.id) FILTER (WHERE o.stage = 'closed_won') * 100.0 / NULLIF(COUNT(DISTINCT o.id), 0)),
                        2
                    ) as win_rate,
                    COUNT(DISTINCT a.id) as total_activities,
                    sp.quota,
                    ROUND(
                        (COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) * 100.0 / NULLIF(sp.quota, 0)),
                        2
                    ) as quota_achievement
                FROM public.sales_persons sp
                LEFT JOIN public.opportunities o ON (
                    sp.id = o.sales_person_id 
                    AND o.close_date >= CURRENT_DATE - INTERVAL '%s days'
                )
                LEFT JOIN public.activities a ON (
                    sp.id = a.sales_person_id
                    AND a.activity_date >= CURRENT_DATE - INTERVAL '%s days'
                )
                WHERE sp.sales_team_id = %s
                AND sp.organization_id = %s
                GROUP BY sp.id, sp.user_id, sp.quota
                ORDER BY total_revenue DESC
            """, [days, days, team_id, self.organization_id])
            
            columns = [col[0] for col in cursor.description]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]