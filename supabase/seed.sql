-- Seed initial response inventory (6 resources)
insert into public.resources (name, type, quantity, unit, location_name, lat, lng)
values
  ('Rescue Boat Alpha', 'boat', 4, 'boats', 'Kurla Depot', 19.0728, 72.8826),
  ('Rescue Boat Bravo', 'boat', 2, 'boats', 'Dadar Depot', 19.0178, 72.8478),
  ('Ambulance Fleet', 'ambulance', 6, 'vehicles', 'KEM Hub', 19.0020, 72.8414),
  ('NDRF Team', 'rescue_team', 3, 'teams', 'Andheri Base', 19.1136, 72.8697),
  ('Emergency Medical Kits', 'medical_kit', 50, 'kits', 'BKC Warehouse', 19.0653, 72.8681),
  ('Mobile Generators', 'generator', 5, 'units', 'Powai Depot', 19.1176, 72.9060)
on conflict (name) do nothing;

-- Promote a user to commander manually (never expose via API or client):
-- update public.profiles set role = 'commander' where id = '<user-uuid>';
