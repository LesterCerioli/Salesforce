-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Create organizations table (multi-tenancy base)
CREATE TABLE public.organizations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_name VARCHAR(200) NOT NULL UNIQUE,
    industry VARCHAR(100),
    size VARCHAR(50) CHECK (size IN ('startup', 'sme', 'enterprise', 'corporation')),
    onboarding_date DATE DEFAULT CURRENT_DATE,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create sales_teams table
CREATE TABLE public.sales_teams (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    team_name VARCHAR(100) NOT NULL,
    manager_id UUID NOT NULL, -- References users table (to be created separately)
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    CONSTRAINT unique_team_per_organization UNIQUE (organization_id, team_name)
);

-- Create sales_persons table
CREATE TABLE public.sales_persons (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL, -- References users table
    sales_team_id UUID REFERENCES public.sales_teams(id) ON DELETE SET NULL,
    hire_date DATE NOT NULL,
    quota DECIMAL(10,2) DEFAULT 0.00,
    base_salary DECIMAL(10,2) DEFAULT 0.00,
    commission_rate DECIMAL(5,2) DEFAULT 10.00 CHECK (commission_rate >= 0 AND commission_rate <= 100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create lead_sources table
CREATE TABLE public.lead_sources (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    source_name VARCHAR(100) NOT NULL,
    cost_per_lead DECIMAL(8,2) DEFAULT 0.00,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    CONSTRAINT unique_source_per_organization UNIQUE (organization_id, source_name)
);

-- Create leads table
CREATE TABLE public.leads (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL,
    phone VARCHAR(20),
    company_name VARCHAR(200),
    job_title VARCHAR(100),
    source_id UUID REFERENCES public.lead_sources(id) ON DELETE SET NULL,
    status VARCHAR(20) DEFAULT 'new' CHECK (status IN ('new', 'contacted', 'qualified', 'unqualified', 'converted')),
    priority VARCHAR(20) DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high', 'urgent')),
    budget DECIMAL(10,2),
    timeline VARCHAR(50),
    assigned_to UUID REFERENCES public.sales_persons(id) ON DELETE SET NULL,
    notes TEXT,
    lead_score INTEGER DEFAULT 0 CHECK (lead_score >= 0 AND lead_score <= 100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create opportunities table
CREATE TABLE public.opportunities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    opportunity_name VARCHAR(200) NOT NULL,
    lead_id UUID NOT NULL REFERENCES public.leads(id) ON DELETE CASCADE,
    sales_person_id UUID NOT NULL REFERENCES public.sales_persons(id) ON DELETE CASCADE,
    stage VARCHAR(20) DEFAULT 'prospecting' CHECK (stage IN (
        'prospecting', 'qualification', 'needs_analysis', 'value_prop', 
        'proposal', 'negotiation', 'closed_won', 'closed_lost'
    )),
    probability INTEGER DEFAULT 0 CHECK (probability >= 0 AND probability <= 100),
    amount DECIMAL(10,2) NOT NULL CHECK (amount >= 0),
    close_date DATE NOT NULL,
    competitors TEXT,
    loss_reason TEXT,
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create activities table
CREATE TABLE public.activities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    sales_person_id UUID NOT NULL REFERENCES public.sales_persons(id) ON DELETE CASCADE,
    related_to UUID NOT NULL REFERENCES public.leads(id) ON DELETE CASCADE,
    activity_type VARCHAR(20) NOT NULL CHECK (activity_type IN ('call', 'email', 'meeting', 'demo', 'proposal')),
    subject VARCHAR(200) NOT NULL,
    description TEXT,
    activity_date TIMESTAMP WITH TIME ZONE NOT NULL,
    duration INTEGER NOT NULL CHECK (duration > 0), -- in minutes
    outcome VARCHAR(100),
    next_steps TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create sales_goals table
CREATE TABLE public.sales_goals (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    sales_team_id UUID REFERENCES public.sales_teams(id) ON DELETE CASCADE,
    sales_person_id UUID REFERENCES public.sales_persons(id) ON DELETE CASCADE,
    goal_type VARCHAR(20) NOT NULL CHECK (goal_type IN ('revenue', 'leads', 'conversion', 'activities')),
    target_value DECIMAL(10,2) NOT NULL CHECK (target_value >= 0),
    current_value DECIMAL(10,2) DEFAULT 0.00 CHECK (current_value >= 0),
    period VARCHAR(20) NOT NULL CHECK (period IN ('daily', 'weekly', 'monthly', 'quarterly', 'yearly')),
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    CHECK (
        (sales_team_id IS NOT NULL AND sales_person_id IS NULL) OR
        (sales_team_id IS NULL AND sales_person_id IS NOT NULL) OR
        (sales_team_id IS NULL AND sales_person_id IS NULL)
    )
);

-- Create commissions table
CREATE TABLE public.commissions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    sales_person_id UUID NOT NULL REFERENCES public.sales_persons(id) ON DELETE CASCADE,
    opportunity_id UUID NOT NULL REFERENCES public.opportunities(id) ON DELETE CASCADE,
    sale_amount DECIMAL(10,2) NOT NULL CHECK (sale_amount >= 0),
    commission_rate DECIMAL(5,2) NOT NULL CHECK (commission_rate >= 0 AND commission_rate <= 100),
    commission_amount DECIMAL(10,2) NOT NULL CHECK (commission_amount >= 0),
    period DATE NOT NULL, -- First day of the commission period month
    paid BOOLEAN DEFAULT FALSE,
    paid_date DATE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create indexes for better performance
CREATE INDEX idx_leads_organization_id ON public.leads(organization_id);
CREATE INDEX idx_leads_status ON public.leads(status);
CREATE INDEX idx_leads_assigned_to ON public.leads(assigned_to);
CREATE INDEX idx_leads_created_at ON public.leads(created_at);

CREATE INDEX idx_opportunities_organization_id ON public.opportunities(organization_id);
CREATE INDEX idx_opportunities_stage ON public.opportunities(stage);
CREATE INDEX idx_opportunities_sales_person_id ON public.opportunities(sales_person_id);
CREATE INDEX idx_opportunities_close_date ON public.opportunities(close_date);

CREATE INDEX idx_activities_organization_id ON public.activities(organization_id);
CREATE INDEX idx_activities_sales_person_id ON public.activities(sales_person_id);
CREATE INDEX idx_activities_activity_date ON public.activities(activity_date);

CREATE INDEX idx_commissions_organization_id ON public.commissions(organization_id);
CREATE INDEX idx_commissions_sales_person_id ON public.commissions(sales_person_id);
CREATE INDEX idx_commissions_period ON public.commissions(period);
CREATE INDEX idx_commissions_paid ON public.commissions(paid);

-- Create updated_at triggers
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_organizations_updated_at BEFORE UPDATE ON public.organizations FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_sales_teams_updated_at BEFORE UPDATE ON public.sales_teams FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_sales_persons_updated_at BEFORE UPDATE ON public.sales_persons FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_leads_updated_at BEFORE UPDATE ON public.leads FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_opportunities_updated_at BEFORE UPDATE ON public.opportunities FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Insert sample data
INSERT INTO public.organizations (organization_name, industry, size) VALUES 
('Acme Corporation', 'Technology', 'enterprise'),
('Global Solutions Inc', 'Consulting', 'corporation');

-- Sample lead sources
INSERT INTO public.lead_sources (organization_id, source_name, cost_per_lead) VALUES
((SELECT id FROM public.organizations WHERE organization_name = 'Acme Corporation'), 'Website', 50.00),
((SELECT id FROM public.organizations WHERE organization_name = 'Acme Corporation'), 'Referral', 0.00),
((SELECT id FROM public.organizations WHERE organization_name = 'Global Solutions Inc'), 'Cold Call', 25.00);