from django.db import connection
from datetime import datetime, timedelta
from decimal import Decimal

class SalesTeamService:
    """Service for sales team data processing using native SQL queries"""
    
    def __init__(self, organization_id):
        self.organization_id = organization_id
    
    def get_team_performance_metrics(self, team_id=None):
        """Get comprehensive team performance metrics using native SQL"""
        with connection.cursor() as cursor:
            query = """
                SELECT 
                    st.id as team_id,
                    st.team_name,
                    COUNT(DISTINCT sp.id) as team_member_count,
                    
                    -- Lead metrics
                    COUNT(DISTINCT l.id) as total_leads,
                    COUNT(DISTINCT l.id) FILTER (WHERE l.status = 'converted') as converted_leads,
                    ROUND(
                        (COUNT(DISTINCT l.id) FILTER (WHERE l.status = 'converted') * 100.0 / NULLIF(COUNT(DISTINCT l.id), 0)),
                        2
                    ) as lead_conversion_rate,
                    
                    -- Opportunity metrics
                    COUNT(DISTINCT o.id) as total_opportunities,
                    COUNT(DISTINCT o.id) FILTER (WHERE o.stage = 'closed_won') as won_opportunities,
                    COUNT(DISTINCT o.id) FILTER (WHERE o.stage = 'closed_lost') as lost_opportunities,
                    COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) as total_revenue,
                    COALESCE(SUM(o.amount) FILTER (WHERE o.stage NOT IN ('closed_won', 'closed_lost')), 0) as pipeline_value,
                    ROUND(
                        (COUNT(DISTINCT o.id) FILTER (WHERE o.stage = 'closed_won') * 100.0 / NULLIF(COUNT(DISTINCT o.id), 0)),
                        2
                    ) as win_rate,
                    
                    -- Activity metrics
                    COUNT(DISTINCT a.id) as total_activities,
                    COALESCE(SUM(a.duration), 0) as total_activity_duration,
                    
                    -- Quota metrics
                    COALESCE(SUM(sp.quota), 0) as total_quota,
                    COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won' AND o.close_date >= DATE_TRUNC('month', CURRENT_DATE)), 0) as current_month_revenue,
                    ROUND(
                        (COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won' AND o.close_date >= DATE_TRUNC('month', CURRENT_DATE)), 0) * 100.0 / NULLIF(SUM(sp.quota), 0)),
                        2
                    ) as quota_achievement_rate
                    
                FROM public.sales_teams st
                LEFT JOIN public.sales_persons sp ON st.id = sp.sales_team_id
                LEFT JOIN public.leads l ON sp.id = l.assigned_to
                LEFT JOIN public.opportunities o ON sp.id = o.sales_person_id
                LEFT JOIN public.activities a ON sp.id = a.sales_person_id
                WHERE st.organization_id = %s
                {team_filter}
                GROUP BY st.id, st.team_name
                ORDER BY total_revenue DESC
            """
            
            if team_id:
                query = query.format(team_filter="AND st.id = %s")
                cursor.execute(query, [self.organization_id, team_id])
            else:
                query = query.format(team_filter="")
                cursor.execute(query, [self.organization_id])
            
            columns = [col[0] for col in cursor.description]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]
    
    def get_team_activity_analysis(self, team_id, days=30):
        """Analyze team activities and productivity using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT 
                    -- Activity type distribution
                    a.activity_type,
                    COUNT(a.id) as activity_count,
                    ROUND(
                        (COUNT(a.id) * 100.0 / NULLIF(SUM(COUNT(a.id)) OVER (), 0)),
                        2
                    ) as percentage,
                    COALESCE(AVG(a.duration), 0) as avg_duration,
                    
                    -- Daily activity trends
                    TO_CHAR(a.activity_date, 'YYYY-MM-DD') as activity_date,
                    COUNT(a.id) as daily_activities,
                    COALESCE(SUM(a.duration), 0) as daily_duration,
                    
                    -- Outcomes analysis
                    a.outcome,
                    COUNT(a.id) as outcome_count,
                    ROUND(
                        (COUNT(a.id) * 100.0 / NULLIF(SUM(COUNT(a.id)) OVER (PARTITION BY a.activity_type), 0)),
                        2
                    ) as outcome_percentage
                    
                FROM public.activities a
                JOIN public.sales_persons sp ON a.sales_person_id = sp.id
                JOIN public.sales_teams st ON sp.sales_team_id = st.id
                WHERE st.organization_id = %s
                AND st.id = %s
                AND a.activity_date >= CURRENT_DATE - INTERVAL '%s days'
                GROUP BY 
                    a.activity_type, 
                    TO_CHAR(a.activity_date, 'YYYY-MM-DD'),
                    a.outcome
                ORDER BY activity_date DESC, activity_count DESC
            """, [self.organization_id, team_id, days])
            
            columns = [col[0] for col in cursor.description]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]
    
    def calculate_team_efficiency_metrics(self, team_id, days=90):
        """Calculate team efficiency metrics using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                WITH team_metrics AS (
                    SELECT 
                        -- Activity to opportunity conversion
                        COUNT(DISTINCT a.id) as total_activities,
                        COUNT(DISTINCT o.id) as opportunities_created,
                        ROUND(
                            (COUNT(DISTINCT o.id) * 100.0 / NULLIF(COUNT(DISTINCT a.id), 0)),
                            2
                        ) as activity_to_opp_conversion,
                        
                        -- Lead response time (simplified)
                        AVG(
                            EXTRACT(EPOCH FROM (a.activity_date - l.created_at)) / 3600
                        ) as avg_lead_response_hours,
                        
                        -- Revenue per activity
                        COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) as total_revenue,
                        ROUND(
                            (COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) / NULLIF(COUNT(DISTINCT a.id), 0)),
                            2
                        ) as revenue_per_activity,
                        
                        -- Deal cycle time
                        AVG(
                            EXTRACT(EPOCH FROM (o.close_date - o.created_at)) / 86400
                        ) FILTER (WHERE o.stage = 'closed_won') as avg_deal_cycle_days
                        
                    FROM public.sales_teams st
                    JOIN public.sales_persons sp ON st.id = sp.sales_team_id
                    LEFT JOIN public.activities a ON sp.id = a.sales_person_id
                    LEFT JOIN public.leads l ON a.related_to = l.id
                    LEFT JOIN public.opportunities o ON sp.id = o.sales_person_id
                    WHERE st.organization_id = %s
                    AND st.id = %s
                    AND a.activity_date >= CURRENT_DATE - INTERVAL '%s days'
                ),
                team_member_metrics AS (
                    SELECT 
                        sp.id as sales_person_id,
                        COUNT(DISTINCT a.id) as activities_per_person,
                        COUNT(DISTINCT o.id) as opportunities_per_person,
                        COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) as revenue_per_person
                    FROM public.sales_persons sp
                    LEFT JOIN public.activities a ON sp.id = a.sales_person_id
                    LEFT JOIN public.opportunities o ON sp.id = o.sales_person_id
                    WHERE sp.sales_team_id = %s
                    AND a.activity_date >= CURRENT_DATE - INTERVAL '%s days'
                    GROUP BY sp.id
                )
                SELECT 
                    tm.*,
                    COALESCE(AVG(tmm.activities_per_person), 0) as avg_activities_per_person,
                    COALESCE(AVG(tmm.opportunities_per_person), 0) as avg_opportunities_per_person,
                    COALESCE(AVG(tmm.revenue_per_person), 0) as avg_revenue_per_person,
                    COALESCE(STDDEV(tmm.revenue_per_person), 0) as revenue_std_dev
                FROM team_metrics tm, team_member_metrics tmm
            """, [self.organization_id, team_id, days, team_id, days])
            
            row = cursor.fetchone()
            return {
                'period_days': days,
                'total_activities': row[0],
                'opportunities_created': row[1],
                'activity_to_opp_conversion': float(row[2]) if row[2] else 0,
                'avg_lead_response_hours': float(row[3]) if row[3] else 0,
                'total_revenue': float(row[4]),
                'revenue_per_activity': float(row[5]) if row[5] else 0,
                'avg_deal_cycle_days': float(row[6]) if row[6] else 0,
                'avg_activities_per_person': float(row[7]),
                'avg_opportunities_per_person': float(row[8]),
                'avg_revenue_per_person': float(row[9]),
                'revenue_std_dev': float(row[10])
            }
    
    def get_team_comparison_report(self, days=90):
        """Compare performance across all teams using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT 
                    st.id as team_id,
                    st.team_name,
                    
                    -- Team composition
                    COUNT(DISTINCT sp.id) as team_size,
                    
                    -- Revenue metrics
                    COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) as total_revenue,
                    COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won' AND o.close_date >= CURRENT_DATE - INTERVAL '%s days'), 0) as period_revenue,
                    COALESCE(AVG(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) as avg_deal_size,
                    
                    -- Activity metrics
                    COUNT(DISTINCT a.id) as total_activities,
                    COUNT(DISTINCT a.id) / NULLIF(COUNT(DISTINCT sp.id), 0) as activities_per_member,
                    
                    -- Conversion metrics
                    COUNT(DISTINCT o.id) FILTER (WHERE o.stage = 'closed_won') as won_opportunities,
                    COUNT(DISTINCT o.id) as total_opportunities,
                    ROUND(
                        (COUNT(DISTINCT o.id) FILTER (WHERE o.stage = 'closed_won') * 100.0 / NULLIF(COUNT(DISTINCT o.id), 0)),
                        2
                    ) as win_rate,
                    
                    -- Quota performance
                    COALESCE(SUM(sp.quota), 0) as total_quota,
                    ROUND(
                        (COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won' AND o.close_date >= CURRENT_DATE - INTERVAL '%s days'), 0) * 100.0 / NULLIF(SUM(sp.quota), 0)),
                        2
                    ) as quota_achievement
                    
                FROM public.sales_teams st
                LEFT JOIN public.sales_persons sp ON st.id = sp.sales_team_id
                LEFT JOIN public.opportunities o ON sp.id = o.sales_person_id
                LEFT JOIN public.activities a ON sp.id = a.sales_person_id
                WHERE st.organization_id = %s
                AND (o.close_date >= CURRENT_DATE - INTERVAL '%s days' OR o.close_date IS NULL)
                GROUP BY st.id, st.team_name
                ORDER BY period_revenue DESC
            """, [days, days, self.organization_id, days])
            
            columns = [col[0] for col in cursor.description]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]