-- =============================================================================
-- SMART MESS PLANNER — SUPABASE POSTGRESQL SCHEMA
-- Run this entire script inside the Supabase Dashboard -> SQL Editor -> New Query
-- =============================================================================

-- Enable pgcrypto for gen_random_uuid() (enabled by default on Supabase)
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- -----------------------------------------------------------------------------
-- 1. USERS TABLE (Students and Cooks)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name VARCHAR(120) NOT NULL CHECK (char_length(trim(full_name)) >= 2),
    roll_number VARCHAR(60) NOT NULL UNIQUE CHECK (char_length(trim(roll_number)) >= 1),
    class VARCHAR(60) NOT NULL CHECK (char_length(trim(class)) >= 1),
    hostel_bed_number VARCHAR(40) NOT NULL CHECK (char_length(trim(hostel_bed_number)) >= 1),
    password_hash TEXT NOT NULL,
    role VARCHAR(16) NOT NULL CHECK (role IN ('student', 'cook')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_roll_number ON public.users (LOWER(roll_number));
CREATE INDEX IF NOT EXISTS idx_users_role ON public.users (role);

-- -----------------------------------------------------------------------------
-- 2. MEAL OPTIONS TABLE (Exactly 4 food options per meal)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.meal_options (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meal_type VARCHAR(16) NOT NULL UNIQUE CHECK (meal_type IN ('breakfast', 'lunch', 'dinner')),
    option_1 VARCHAR(120) NOT NULL CHECK (char_length(trim(option_1)) >= 1),
    option_2 VARCHAR(120) NOT NULL CHECK (char_length(trim(option_2)) >= 1),
    option_3 VARCHAR(120) NOT NULL CHECK (char_length(trim(option_3)) >= 1),
    option_4 VARCHAR(120) NOT NULL CHECK (char_length(trim(option_4)) >= 1),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -----------------------------------------------------------------------------
-- 3. MEAL AVAILABILITY TABLE (One submission per student per meal per date)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.meal_availability (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    meal_type VARCHAR(16) NOT NULL CHECK (meal_type IN ('breakfast', 'lunch', 'dinner')),
    meal_date DATE NOT NULL DEFAULT CURRENT_DATE,
    is_available BOOLEAN NOT NULL,
    absence_reason TEXT,
    selected_food VARCHAR(120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_student_meal_date UNIQUE (student_id, meal_type, meal_date),
    CONSTRAINT chk_availability_details CHECK (
        (is_available = TRUE AND selected_food IS NOT NULL AND char_length(trim(selected_food)) >= 1)
        OR
        (is_available = FALSE AND absence_reason IS NOT NULL AND char_length(trim(absence_reason)) >= 1)
    )
);

CREATE INDEX IF NOT EXISTS idx_meal_availability_date_meal
    ON public.meal_availability (meal_date, meal_type, is_available);

-- -----------------------------------------------------------------------------
-- 4. MEAL RECORDS TABLE (Cook-entered meal preparation & waste records per date)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.meal_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meal_type VARCHAR(16) NOT NULL CHECK (meal_type IN ('breakfast', 'lunch', 'dinner')),
    meal_date DATE NOT NULL DEFAULT CURRENT_DATE,
    students_ate INTEGER NOT NULL CHECK (students_ate >= 0),
    plates_prepared INTEGER NOT NULL CHECK (plates_prepared >= 0),
    plates_wasted INTEGER NOT NULL CHECK (plates_wasted >= 0),
    plates_used INTEGER NOT NULL CHECK (plates_used >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_meal_record_date UNIQUE (meal_type, meal_date),
    CONSTRAINT chk_plates_math CHECK (
        plates_wasted <= plates_prepared
        AND plates_used = (plates_prepared - plates_wasted)
    )
);

CREATE INDEX IF NOT EXISTS idx_meal_records_date_meal
    ON public.meal_records (meal_date, meal_type);

-- -----------------------------------------------------------------------------
-- 5. REVIEWS TABLE (Student food ratings 1-5 and written feedback)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    meal_type VARCHAR(16) NOT NULL CHECK (meal_type IN ('breakfast', 'lunch', 'dinner')),
    meal_date DATE NOT NULL DEFAULT CURRENT_DATE,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    feedback TEXT NOT NULL CHECK (char_length(trim(feedback)) >= 1),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_reviews_meal_date
    ON public.reviews (meal_type, meal_date, created_at DESC);

-- -----------------------------------------------------------------------------
-- 6. SECURITY: ROW LEVEL SECURITY (RLS)
-- -----------------------------------------------------------------------------
-- Enable RLS on all tables so direct public/anon browser access is blocked.
-- Your Flask backend should connect using the Supabase `service_role` key
-- stored ONLY in server-side environment variables (.env / Vercel env vars).
-- Never expose SUPABASE_KEY in frontend JavaScript or public files.
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.meal_options ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.meal_availability ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.meal_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reviews ENABLE ROW LEVEL SECURITY;

-- Note: service_role automatically bypasses RLS. No anon policies are granted,
-- ensuring zero direct unauthenticated access to user or meal data.
