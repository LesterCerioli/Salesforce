from django.db import connection
from datetime import datetime, timedelta
from decimal import Decimal
from django.utils import timezone

class LeadProcessingService:
    """Service for lead data processing using native SQL queries"""
    
    def __init__(self, organization_id):
        self.organization_id = organization_id
    
    def calculate_lead_scores(self):
        """Calculate and update lead scores using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE public.leads 
                SET lead_score = (
                    -- Budget scoring
                    CASE 
                        WHEN budget > 10000 THEN 30
                        WHEN budget > 5000 THEN 20
                        WHEN budget > 1000 THEN 10
                        ELSE 0
                    END +
                    -- Company info scoring
                    CASE 
                        WHEN company_name IS NOT NULL THEN 15
                        ELSE 0
                    END +
                    -- Job title scoring
                    CASE 
                        WHEN job_title ILIKE ANY(ARRAY['%manager%', '%director%', '%vp%', '%c-level%']) THEN 20
                        ELSE 0
                    END +
                    -- Contact completeness
                    CASE 
                        WHEN email IS NOT NULL AND phone IS NOT NULL THEN 15
                        WHEN email IS NOT NULL OR phone IS NOT NULL THEN 10
                        ELSE 0
                    END +
                    -- Source scoring
                    COALESCE((
                        SELECT 
                            CASE 
                                WHEN source_name ILIKE '%referral%' THEN 25
                                WHEN source_name ILIKE '%website%' THEN 20
                                WHEN source_name ILIKE '%event%' THEN 15
                                WHEN source_name ILIKE '%cold call%' THEN 5
                                ELSE 0
                            END
                        FROM public.lead_sources 
                        WHERE id = leads.source_id
                    ), 0)
                ),
                updated_at = NOW()
                WHERE organization_id = %s
                AND lead_score != (
                    -- Recalculate to avoid unnecessary updates
                    CASE 
                        WHEN budget > 10000 THEN 30
                        WHEN budget > 5000 THEN 20
                        WHEN budget > 1000 THEN 10
                        ELSE 0
                    END +
                    CASE 
                        WHEN company_name IS NOT NULL THEN 15
                        ELSE 0
                    END +
                    CASE 
                        WHEN job_title ILIKE ANY(ARRAY['%manager%', '%director%', '%vp%', '%c-level%']) THEN 20
                        ELSE 0
                    END +
                    CASE 
                        WHEN email IS NOT NULL AND phone IS NOT NULL THEN 15
                        WHEN email IS NOT NULL OR phone IS NOT NULL THEN 10
                        ELSE 0
                    END +
                    COALESCE((
                        SELECT 
                            CASE 
                                WHEN source_name ILIKE '%referral%' THEN 25
                                WHEN source_name ILIKE '%website%' THEN 20
                                WHEN source_name ILIKE '%event%' THEN 15
                                WHEN source_name ILIKE '%cold call%' THEN 5
                                ELSE 0
                            END
                        FROM public.lead_sources 
                        WHERE id = leads.source_id
                    ), 0)
                )
            """, [self.organization_id])
            
            return cursor.rowcount
    
    def get_lead_conversion_metrics(self, days=30):
        """Get lead conversion metrics using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT 
                    COUNT(*) as total_leads,
                    COUNT(*) FILTER (WHERE status = 'converted') as converted_leads,
                    COUNT(*) FILTER (WHERE status = 'contacted') as contacted_leads,
                    COUNT(*) FILTER (WHERE status = 'qualified') as qualified_leads,
                    ROUND(
                        (COUNT(*) FILTER (WHERE status = 'converted') * 100.0 / NULLIF(COUNT(*), 0)),
                        2
                    ) as conversion_rate,
                    ROUND(
                        (COUNT(*) FILTER (WHERE status IN ('contacted', 'qualified', 'converted')) * 100.0 / NULLIF(COUNT(*), 0)),
                        2
                    ) as contact_rate,
                    ROUND(
                        (COUNT(*) FILTER (WHERE status = 'qualified') * 100.0 / NULLIF(COUNT(*) FILTER (WHERE status = 'contacted'), 0)),
                        2
                    ) as qualification_rate
                FROM public.leads
                WHERE organization_id = %s
                AND created_at >= CURRENT_DATE - INTERVAL '%s days'
            """, [self.organization_id, days])
            
            row = cursor.fetchone()
            return {
                'period_days': days,
                'total_leads': row[0],
                'converted_leads': row[1],
                'contacted_leads': row[2],
                'qualified_leads': row[3],
                'conversion_rate': float(row[4]) if row[4] else 0,
                'contact_rate': float(row[5]) if row[5] else 0,
                'qualification_rate': float(row[6]) if row[6] else 0,
            }
    
    def get_source_performance(self, days=90):
        """Analyze lead source performance using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT 
                    ls.source_name,
                    COUNT(l.id) as total_leads,
                    COUNT(l.id) FILTER (WHERE l.status = 'converted') as converted_leads,
                    ROUND(
                        (COUNT(l.id) FILTER (WHERE l.status = 'converted') * 100.0 / NULLIF(COUNT(l.id), 0)),
                        2
                    ) as conversion_rate,
                    ROUND(AVG(l.lead_score), 2) as avg_lead_score
                FROM public.leads l
                LEFT JOIN public.lead_sources ls ON l.source_id = ls.id
                WHERE l.organization_id = %s
                AND l.created_at >= CURRENT_DATE - INTERVAL '%s days'
                GROUP BY ls.id, ls.source_name
                ORDER BY conversion_rate DESC
            """, [self.organization_id, days])
            
            columns = [col[0] for col in cursor.description]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]
    
    def auto_assign_leads(self):
        """Auto-assign unassigned leads using native SQL"""
        with connection.cursor() as cursor:
            cursor.execute("""
                WITH lead_counts AS (
                    SELECT 
                        sp.id as sales_person_id,
                        COUNT(l.id) as current_lead_count
                    FROM public.sales_persons sp
                    LEFT JOIN public.leads l ON sp.id = l.assigned_to 
                        AND l.status IN ('new', 'contacted', 'qualified')
                    WHERE sp.organization_id = %s
                    GROUP BY sp.id
                ),
                unassigned_leads AS (
                    SELECT id
                    FROM public.leads
                    WHERE organization_id = %s
                    AND assigned_to IS NULL
                    AND status = 'new'
                    ORDER BY created_at
                ),
                assignment AS (
                    SELECT 
                        ul.id as lead_id,
                        lc.sales_person_id,
                        ROW_NUMBER() OVER (PARTITION BY lc.sales_person_id ORDER BY lc.current_lead_count) as rn
                    FROM unassigned_leads ul
                    CROSS JOIN lead_counts lc
                )
                UPDATE public.leads l
                SET assigned_to = a.sales_person_id,
                    updated_at = NOW()
                FROM assignment a
                WHERE l.id = a.lead_id
                AND a.rn = 1
                RETURNING l.id, l.assigned_to
            """, [self.organization_id, self.organization_id])
            
            return cursor.rowcount