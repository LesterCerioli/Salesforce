from django.db import connection
from datetime import datetime, timedelta
from decimal import Decimal

class SalesGoalService:
    """Service for sales goal data processing using native SQL queries"""
    
    def __init__(self, organization_id):
        self.organization_id = organization_id
    
    def calculate_goal_progress(self, goal_type=None, period=None):
        """Calculate progress for all sales goals using native SQL"""
        with connection.cursor() as cursor:
            query = """
                WITH goal_progress AS (
                    SELECT 
                        sg.id as goal_id,
                        sg.goal_type,
                        sg.target_value,
                        sg.current_value,
                        sg.period,
                        sg.start_date,
                        sg.end_date,
                        sg.is_active,
                        
                        -- Progress calculation
                        ROUND(
                            (sg.current_value * 100.0 / NULLIF(sg.target_value, 0)),
                            2
                        ) as progress_percentage,
                        
                        -- Remaining value
                        GREATEST(sg.target_value - sg.current_value, 0) as remaining_value,
                        
                        -- Days elapsed and remaining
                        CASE 
                            WHEN sg.end_date < CURRENT_DATE THEN 0
                            ELSE GREATEST(sg.end_date - CURRENT_DATE, 0)
                        END as days_remaining,
                        CURRENT_DATE - sg.start_date as days_elapsed,
                        
                        -- Goal owner information
                        COALESCE(sp.user_id, st.id::text, 'Organization') as goal_owner,
                        CASE 
                            WHEN sg.sales_person_id IS NOT NULL THEN 'Salesperson'
                            WHEN sg.sales_team_id IS NOT NULL THEN 'Team'
                            ELSE 'Organization'
                        END as goal_scope,
                        
                        -- Performance status
                        CASE 
                            WHEN sg.current_value >= sg.target_value THEN 'Achieved'
                            WHEN (sg.current_value * 100.0 / NULLIF(sg.target_value, 0)) >= 80 THEN 'On Track'
                            WHEN (sg.current_value * 100.0 / NULLIF(sg.target_value, 0)) >= 50 THEN 'Needs Attention'
                            ELSE 'At Risk'
                        END as performance_status,
                        
                        -- Required daily pace
                        CASE 
                            WHEN sg.end_date > CURRENT_DATE THEN
                                (sg.target_value - sg.current_value) / NULLIF((sg.end_date - CURRENT_DATE), 0)
                            ELSE 0
                        END as required_daily_pace
                        
                    FROM public.sales_goals sg
                    LEFT JOIN public.sales_persons sp ON sg.sales_person_id = sp.id
                    LEFT JOIN public.sales_teams st ON sg.sales_team_id = st.id
                    WHERE sg.organization_id = %s
                    AND sg.is_active = true
                    {goal_type_filter}
                    {period_filter}
                ),
                goal_metrics AS (
                    SELECT 
                        COUNT(*) as total_goals,
                        COUNT(*) FILTER (WHERE performance_status = 'Achieved') as achieved_goals,
                        COUNT(*) FILTER (WHERE performance_status = 'On Track') as on_track_goals,
                        COUNT(*) FILTER (WHERE performance_status = 'Needs Attention') as needs_attention_goals,
                        COUNT(*) FILTER (WHERE performance_status = 'At Risk') as at_risk_goals,
                        ROUND(AVG(progress_percentage), 2) as avg_progress,
                        COALESCE(SUM(target_value), 0) as total_target_value,
                        COALESCE(SUM(current_value), 0) as total_current_value
                    FROM goal_progress
                )
                SELECT 
                    gp.*,
                    gm.total_goals,
                    gm.achieved_goals,
                    gm.on_track_goals,
                    gm.needs_attention_goals,
                    gm.at_risk_goals,
                    gm.avg_progress,
                    gm.total_target_value,
                    gm.total_current_value
                FROM goal_progress gp, goal_metrics gm
                ORDER BY 
                    performance_status,
                    progress_percentage DESC
            """
            
            params = [self.organization_id]
            
            if goal_type:
                query = query.replace("{goal_type_filter}", "AND sg.goal_type = %s")
                params.append(goal_type)
            else:
                query = query.replace("{goal_type_filter}", "")
            
            if period:
                query = query.replace("{period_filter}", "AND sg.period = %s")
                params.append(period)
            else:
                query = query.replace("{period_filter}", "")
            
            cursor.execute(query, params)
            
            columns = [col[0] for col in cursor.description]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]
    
    def update_goal_progress(self):
        """Automatically update goal progress based on actual performance using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                -- Update revenue goals
                UPDATE public.sales_goals sg
                SET current_value = (
                    SELECT COALESCE(SUM(o.amount), 0)
                    FROM public.opportunities o
                    WHERE o.stage = 'closed_won'
                    AND o.close_date BETWEEN sg.start_date AND sg.end_date
                    AND (
                        (sg.sales_person_id IS NOT NULL AND o.sales_person_id = sg.sales_person_id) OR
                        (sg.sales_team_id IS NOT NULL AND o.sales_person_id IN (
                            SELECT id FROM public.sales_persons WHERE sales_team_id = sg.sales_team_id
                        )) OR
                        (sg.sales_person_id IS NULL AND sg.sales_team_id IS NULL AND o.organization_id = sg.organization_id)
                    )
                ),
                updated_at = NOW()
                WHERE sg.organization_id = %s
                AND sg.goal_type = 'revenue'
                AND sg.is_active = true
                AND sg.current_value != (
                    SELECT COALESCE(SUM(o.amount), 0)
                    FROM public.opportunities o
                    WHERE o.stage = 'closed_won'
                    AND o.close_date BETWEEN sg.start_date AND sg.end_date
                    AND (
                        (sg.sales_person_id IS NOT NULL AND o.sales_person_id = sg.sales_person_id) OR
                        (sg.sales_team_id IS NOT NULL AND o.sales_person_id IN (
                            SELECT id FROM public.sales_persons WHERE sales_team_id = sg.sales_team_id
                        )) OR
                        (sg.sales_person_id IS NULL AND sg.sales_team_id IS NULL AND o.organization_id = sg.organization_id)
                    )
                )
            """, [self.organization_id])
            
            revenue_updated = cursor.rowcount
            
            cursor.execute("""
                -- Update lead goals
                UPDATE public.sales_goals sg
                SET current_value = (
                    SELECT COUNT(*)
                    FROM public.leads l
                    WHERE l.created_at BETWEEN sg.start_date AND sg.end_date
                    AND (
                        (sg.sales_person_id IS NOT NULL AND l.assigned_to = sg.sales_person_id) OR
                        (sg.sales_team_id IS NOT NULL AND l.assigned_to IN (
                            SELECT id FROM public.sales_persons WHERE sales_team_id = sg.sales_team_id
                        )) OR
                        (sg.sales_person_id IS NULL AND sg.sales_team_id IS NULL AND l.organization_id = sg.organization_id)
                    )
                ),
                updated_at = NOW()
                WHERE sg.organization_id = %s
                AND sg.goal_type = 'leads'
                AND sg.is_active = true
                AND sg.current_value != (
                    SELECT COUNT(*)
                    FROM public.leads l
                    WHERE l.created_at BETWEEN sg.start_date AND sg.end_date
                    AND (
                        (sg.sales_person_id IS NOT NULL AND l.assigned_to = sg.sales_person_id) OR
                        (sg.sales_team_id IS NOT NULL AND l.assigned_to IN (
                            SELECT id FROM public.sales_persons WHERE sales_team_id = sg.sales_team_id
                        )) OR
                        (sg.sales_person_id IS NULL AND sg.sales_team_id IS NULL AND l.organization_id = sg.organization_id)
                    )
                )
            """, [self.organization_id])
            
            lead_updated = cursor.rowcount
            
            cursor.execute("""
                -- Update activity goals
                UPDATE public.sales_goals sg
                SET current_value = (
                    SELECT COUNT(*)
                    FROM public.activities a
                    WHERE a.activity_date BETWEEN sg.start_date AND sg.end_date
                    AND (
                        (sg.sales_person_id IS NOT NULL AND a.sales_person_id = sg.sales_person_id) OR
                        (sg.sales_team_id IS NOT NULL AND a.sales_person_id IN (
                            SELECT id FROM public.sales_persons WHERE sales_team_id = sg.sales_team_id
                        )) OR
                        (sg.sales_person_id IS NULL AND sg.sales_team_id IS NULL AND a.organization_id = sg.organization_id)
                    )
                ),
                updated_at = NOW()
                WHERE sg.organization_id = %s
                AND sg.goal_type = 'activities'
                AND sg.is_active = true
                AND sg.current_value != (
                    SELECT COUNT(*)
                    FROM public.activities a
                    WHERE a.activity_date BETWEEN sg.start_date AND sg.end_date
                    AND (
                        (sg.sales_person_id IS NOT NULL AND a.sales_person_id = sg.sales_person_id) OR
                        (sg.sales_team_id IS NOT NULL AND a.sales_person_id IN (
                            SELECT id FROM public.sales_persons WHERE sales_team_id = sg.sales_team_id
                        )) OR
                        (sg.sales_person_id IS NULL AND sg.sales_team_id IS NULL AND a.organization_id = sg.organization_id)
                    )
                )
            """, [self.organization_id])
            
            activity_updated = cursor.rowcount
            
            return {
                'revenue_goals_updated': revenue_updated,
                'lead_goals_updated': lead_updated,
                'activity_goals_updated': activity_updated,
                'total_goals_updated': revenue_updated + lead_updated + activity_updated
            }
    
    def get_goal_forecasting(self, months=6):
        """Forecast goal achievement based on current trends using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                WITH monthly_trends AS (
                    SELECT 
                        sg.goal_type,
                        DATE_TRUNC('month', CURRENT_DATE) + (n || ' months')::INTERVAL as forecast_month,
                        sg.target_value,
                        sg.current_value,
                        
                        -- Historical growth rate (simplified)
                        COALESCE(
                            LAG(sg.current_value) OVER (PARTITION BY sg.goal_type ORDER BY sg.start_date),
                            sg.current_value
                        ) as previous_value,
                        
                        -- Calculate monthly growth rate
                        CASE 
                            WHEN LAG(sg.current_value) OVER (PARTITION BY sg.goal_type ORDER BY sg.start_date) > 0 THEN
                                (sg.current_value - LAG(sg.current_value) OVER (PARTITION BY sg.goal_type ORDER BY sg.start_date)) 
                                / LAG(sg.current_value) OVER (PARTITION BY sg.goal_type ORDER BY sg.start_date)
                            ELSE 0.1  -- Default 10% growth if no history
                        END as growth_rate
                        
                    FROM public.sales_goals sg
                    CROSS JOIN generate_series(0, %s - 1) n
                    WHERE sg.organization_id = %s
                    AND sg.is_active = true
                    AND sg.period = 'monthly'
                    AND sg.end_date >= CURRENT_DATE
                ),
                forecast_calculation AS (
                    SELECT 
                        goal_type,
                        forecast_month,
                        target_value,
                        current_value,
                        growth_rate,
                        
                        -- Forecasted value
                        current_value * POWER(1 + growth_rate, 
                            EXTRACT(MONTH FROM forecast_month) - EXTRACT(MONTH FROM CURRENT_DATE)
                        ) as forecasted_value,
                        
                        -- Projected completion
                        CASE 
                            WHEN current_value * POWER(1 + growth_rate, 
                                EXTRACT(MONTH FROM forecast_month) - EXTRACT(MONTH FROM CURRENT_DATE)
                            ) >= target_value THEN 'Yes'
                            ELSE 'No'
                        END as will_achieve,
                        
                        -- Confidence score (simplified)
                        CASE 
                            WHEN growth_rate > 0.2 THEN 'High'
                            WHEN growth_rate > 0.1 THEN 'Medium'
                            ELSE 'Low'
                        END as confidence_level
                        
                    FROM monthly_trends
                )
                SELECT 
                    goal_type,
                    TO_CHAR(forecast_month, 'YYYY-MM') as month,
                    target_value,
                    current_value,
                    ROUND(forecasted_value::numeric, 2) as forecasted_value,
                    ROUND(growth_rate * 100, 2) as growth_rate_percentage,
                    will_achieve,
                    confidence_level,
                    ROUND(
                        (forecasted_value * 100.0 / NULLIF(target_value, 0)),
                        2
                    ) as projected_completion
                FROM forecast_calculation
                ORDER BY goal_type, forecast_month
            """, [months, self.organization_id])
            
            columns = [col[0] for col in cursor.description]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]