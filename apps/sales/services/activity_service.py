from django.db import connection
from datetime import datetime, timedelta

class ActivityService:
    """Service for activity data processing using native SQL queries"""
    
    def __init__(self, organization_id):
        self.organization_id = organization_id
    
    def get_activity_analytics(self, days=30, sales_person_id=None):
        """Get comprehensive activity analytics using native SQL"""
        with connection.cursor() as cursor:
            query = """
                WITH activity_summary AS (
                    SELECT 
                        -- Overall metrics
                        COUNT(*) as total_activities,
                        COALESCE(SUM(duration), 0) as total_duration,
                        ROUND(AVG(duration), 2) as avg_duration,
                        
                        -- Activity type distribution
                        JSON_AGG(
                            JSON_BUILD_OBJECT(
                                'activity_type', activity_type,
                                'count', type_count,
                                'percentage', type_percentage,
                                'total_duration', type_duration,
                                'avg_duration', type_avg_duration
                            )
                        ) as type_breakdown,
                        
                        -- Daily trends
                        JSON_AGG(
                            JSON_BUILD_OBJECT(
                                'date', activity_date,
                                'count', daily_count,
                                'total_duration', daily_duration
                            )
                        ) as daily_trends,
                        
                        -- Outcome analysis
                        JSON_AGG(
                            JSON_BUILD_OBJECT(
                                'outcome', outcome,
                                'count', outcome_count,
                                'percentage', outcome_percentage
                            )
                        ) as outcome_analysis
                        
                    FROM (
                        -- Activity type breakdown
                        SELECT 
                            activity_type,
                            COUNT(*) as type_count,
                            ROUND(
                                (COUNT(*) * 100.0 / SUM(COUNT(*)) OVER ()),
                                2
                            ) as type_percentage,
                            COALESCE(SUM(duration), 0) as type_duration,
                            ROUND(AVG(duration), 2) as type_avg_duration
                        FROM public.activities
                        WHERE organization_id = %s
                        {sales_person_filter}
                        AND activity_date >= CURRENT_DATE - INTERVAL '%s days'
                        GROUP BY activity_type
                    ) type_data,
                    
                    (
                        -- Daily trends
                        SELECT 
                            TO_CHAR(activity_date, 'YYYY-MM-DD') as activity_date,
                            COUNT(*) as daily_count,
                            COALESCE(SUM(duration), 0) as daily_duration
                        FROM public.activities
                        WHERE organization_id = %s
                        {sales_person_filter}
                        AND activity_date >= CURRENT_DATE - INTERVAL '%s days'
                        GROUP BY TO_CHAR(activity_date, 'YYYY-MM-DD')
                        ORDER BY activity_date DESC
                        LIMIT 30
                    ) daily_data,
                    
                    (
                        -- Outcome analysis
                        SELECT 
                            COALESCE(outcome, 'No Outcome') as outcome,
                            COUNT(*) as outcome_count,
                            ROUND(
                                (COUNT(*) * 100.0 / SUM(COUNT(*)) OVER ()),
                                2
                            ) as outcome_percentage
                        FROM public.activities
                        WHERE organization_id = %s
                        {sales_person_filter}
                        AND activity_date >= CURRENT_DATE - INTERVAL '%s days'
                        GROUP BY outcome
                    ) outcome_data
                ),
                conversion_metrics AS (
                    SELECT 
                        -- Activity to opportunity conversion
                        COUNT(DISTINCT a.id) as total_activities,
                        COUNT(DISTINCT o.id) as opportunities_created,
                        ROUND(
                            (COUNT(DISTINCT o.id) * 100.0 / NULLIF(COUNT(DISTINCT a.id), 0)),
                            2
                        ) as activity_to_opp_rate,
                        
                        -- Activity to lead conversion
                        COUNT(DISTINCT l.id) as leads_touched,
                        ROUND(
                            (COUNT(DISTINCT l.id) * 100.0 / NULLIF(COUNT(DISTINCT a.id), 0)),
                            2
                        ) as activity_to_lead_rate
                        
                    FROM public.activities a
                    LEFT JOIN public.opportunities o ON a.related_to = o.lead_id
                    LEFT JOIN public.leads l ON a.related_to = l.id
                    WHERE a.organization_id = %s
                    {sales_person_filter}
                    AND a.activity_date >= CURRENT_DATE - INTERVAL '%s days'
                )
                SELECT 
                    asum.total_activities,
                    asum.total_duration,
                    asum.avg_duration,
                    asum.type_breakdown,
                    asum.daily_trends,
                    asum.outcome_analysis,
                    cm.activity_to_opp_rate,
                    cm.activity_to_lead_rate,
                    cm.opportunities_created,
                    cm.leads_touched
                FROM activity_summary asum, conversion_metrics cm
            """
            
            if sales_person_id:
                query = query.replace("{sales_person_filter}", "AND sales_person_id = %s")
                params = [
                    self.organization_id, sales_person_id, days,
                    self.organization_id, sales_person_id, days,
                    self.organization_id, sales_person_id, days,
                    self.organization_id, sales_person_id, days
                ]
            else:
                query = query.replace("{sales_person_filter}", "")
                params = [
                    self.organization_id, days,
                    self.organization_id, days,
                    self.organization_id, days,
                    self.organization_id, days
                ]
            
            cursor.execute(query, params)
            row = cursor.fetchone()
            
            return {
                'period_days': days,
                'total_activities': row[0],
                'total_duration': row[1],
                'avg_duration': float(row[2]) if row[2] else 0,
                'type_breakdown': row[3] if row[3] else [],
                'daily_trends': row[4] if row[4] else [],
                'outcome_analysis': row[5] if row[5] else [],
                'activity_to_opp_rate': float(row[6]) if row[6] else 0,
                'activity_to_lead_rate': float(row[7]) if row[7] else 0,
                'opportunities_created': row[8],
                'leads_touched': row[9]
            }
    
    def analyze_activity_patterns(self, days=90):
        """Analyze activity patterns and trends using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                WITH time_analysis AS (
                    SELECT 
                        -- Hourly distribution
                        EXTRACT(HOUR FROM activity_date) as activity_hour,
                        COUNT(*) as activity_count,
                        ROUND(
                            (COUNT(*) * 100.0 / SUM(COUNT(*)) OVER ()),
                            2
                        ) as hour_percentage,
                        
                        -- Day of week distribution
                        TO_CHAR(activity_date, 'Day') as day_of_week,
                        COUNT(*) as day_count,
                        ROUND(
                            (COUNT(*) * 100.0 / SUM(COUNT(*)) OVER ()),
                            2
                        ) as day_percentage,
                        
                        -- Duration analysis
                        CASE 
                            WHEN duration < 15 THEN 'Short (<15min)'
                            WHEN duration < 60 THEN 'Medium (15-60min)'
                            ELSE 'Long (>60min)'
                        END as duration_category,
                        COUNT(*) as duration_count,
                        ROUND(
                            (COUNT(*) * 100.0 / SUM(COUNT(*)) OVER ()),
                            2
                        ) as duration_percentage
                        
                    FROM public.activities
                    WHERE organization_id = %s
                    AND activity_date >= CURRENT_DATE - INTERVAL '%s days'
                    GROUP BY 
                        EXTRACT(HOUR FROM activity_date),
                        TO_CHAR(activity_date, 'Day'),
                        CASE 
                            WHEN duration < 15 THEN 'Short (<15min)'
                            WHEN duration < 60 THEN 'Medium (15-60min)'
                            ELSE 'Long (>60min)'
                        END
                ),
                productivity_analysis AS (
                    SELECT 
                        -- Activities per salesperson
                        sp.id as sales_person_id,
                        COUNT(a.id) as activities_count,
                        COALESCE(SUM(a.duration), 0) as total_duration,
                        ROUND(AVG(a.duration), 2) as avg_duration,
                        
                        -- Conversion rates
                        COUNT(DISTINCT o.id) as opportunities_created,
                        ROUND(
                            (COUNT(DISTINCT o.id) * 100.0 / NULLIF(COUNT(a.id), 0)),
                            2
                        ) as activity_conversion_rate,
                        
                        -- Revenue generated
                        COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) as revenue_generated,
                        ROUND(
                            (COALESCE(SUM(o.amount) FILTER (WHERE o.stage = 'closed_won'), 0) / NULLIF(COUNT(a.id), 0)),
                            2
                        ) as revenue_per_activity
                        
                    FROM public.activities a
                    JOIN public.sales_persons sp ON a.sales_person_id = sp.id
                    LEFT JOIN public.opportunities o ON a.related_to = o.lead_id
                    WHERE a.organization_id = %s
                    AND a.activity_date >= CURRENT_DATE - INTERVAL '%s days'
                    GROUP BY sp.id
                )
                SELECT 
                    -- Time analysis
                    (SELECT JSON_AGG(ROW_TO_JSON(time_analysis)) FROM time_analysis) as time_patterns,
                    
                    -- Productivity analysis
                    (SELECT JSON_AGG(ROW_TO_JSON(productivity_analysis)) FROM productivity_analysis) as productivity_metrics,
                    
                    -- Overall statistics
                    (SELECT 
                        JSON_BUILD_OBJECT(
                            'total_activities', COUNT(*),
                            'avg_daily_activities', ROUND(COUNT(*)::decimal / %s, 2),
                            'most_common_activity', (
                                SELECT activity_type 
                                FROM public.activities 
                                WHERE organization_id = %s 
                                AND activity_date >= CURRENT_DATE - INTERVAL '%s days'
                                GROUP BY activity_type 
                                ORDER BY COUNT(*) DESC 
                                LIMIT 1
                            ),
                            'peak_activity_hour', (
                                SELECT EXTRACT(HOUR FROM activity_date)::int
                                FROM public.activities 
                                WHERE organization_id = %s 
                                AND activity_date >= CURRENT_DATE - INTERVAL '%s days'
                                GROUP BY EXTRACT(HOUR FROM activity_date)
                                ORDER BY COUNT(*) DESC 
                                LIMIT 1
                            )
                        )
                    FROM public.activities 
                    WHERE organization_id = %s
                    AND activity_date >= CURRENT_DATE - INTERVAL '%s days'
                    ) as overall_stats
            """, [
                self.organization_id, days,
                self.organization_id, days,
                days, self.organization_id, days,
                self.organization_id, days,
                self.organization_id, days
            ])
            
            row = cursor.fetchone()
            return {
                'time_patterns': row[0] if row[0] else [],
                'productivity_metrics': row[1] if row[1] else [],
                'overall_stats': row[2] if row[2] else {}
            }