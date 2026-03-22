-- Запусти этот SQL в Supabase Dashboard → SQL Editor
-- Он добавляет явные политики разрешения для всех операций

-- Сначала убедимся что RLS выключен
ALTER TABLE users DISABLE ROW LEVEL SECURITY;
ALTER TABLE streams DISABLE ROW LEVEL SECURITY;
ALTER TABLE leads DISABLE ROW LEVEL SECURITY;

-- На всякий случай добавляем политики для anon и service_role
-- (если RLS когда-либо включится обратно)

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
CREATE POLICY "allow_all_users" ON users FOR ALL TO anon, service_role USING (true) WITH CHECK (true);

ALTER TABLE streams ENABLE ROW LEVEL SECURITY;
CREATE POLICY "allow_all_streams" ON streams FOR ALL TO anon, service_role USING (true) WITH CHECK (true);

ALTER TABLE leads ENABLE ROW LEVEL SECURITY;
CREATE POLICY "allow_all_leads" ON leads FOR ALL TO anon, service_role USING (true) WITH CHECK (true);
