-- FreshKart Supermarket — Clean Production Seed (Products & Essentials Only)
-- Includes: store_settings, gps_zones, gps_policy, Admin account (ADM-01),
--           8 categories, and 14 products (units_sold reset to 0).
-- Excludes: all demo customers, addresses, carts, orders, payments, refunds,
--           webhooks, GPS breadcrumbs, shift logs, issues, notifications, and audit logs.
--
-- Default Admin login (CHANGE PASSWORD immediately after first login):
--   Email   : admin@freshkart-demo.in
--   Password: Demo@2026

USE `freshkart_db`;

-- 1. Store Settings (singleton id=1)
INSERT IGNORE INTO `store_settings` (
  `id`, `store_name`, `store_address`, `hub_lat`, `hub_lng`,
  `flat_delivery_fee`, `min_order_value`, `cancellation_cutoff`,
  `max_orders_per_partner`, `tax_display`, `partial_refunds`,
  `store_hours`, `staff_auth_mode`, `fssai_license`,
  `grievance_officer`, `grievance_email`, `grievance_phone`,
  `privacy_url`, `terms_url`, `refund_policy_url`, `delete_account_url`
) VALUES (
  1,
  'FreshKart Supermarket — Anna Nagar West',
  'No. 42, 2nd Avenue, Anna Nagar West, Chennai, Tamil Nadu 600040',
  13.085000, 80.210100,
  25.00, 150.00, 'Packing',
  2, 'Inclusive of all taxes (GST)', 1,
  '07:00 AM - 10:00 PM', 'Email + Password', '12426002001489',
  'S. Karthikeyan (Grievance Officer)', 'grievance@freshkart-demo.in', '+91 44 2628 4400',
  'https://freshkart-demo.in/privacy',
  'https://freshkart-demo.in/terms',
  'https://freshkart-demo.in/refund-policy',
  'https://freshkart-demo.in/delete-account'
);

-- 2. GPS Serviceable Zones (5 Chennai PIN zones)
INSERT IGNORE INTO `gps_zones` (`pin`, `label`, `center_lat`, `center_lng`, `radius_km`, `is_active`, `color_hex`) VALUES
  ('600040', 'Anna Nagar West', 13.085000, 80.210100, 3.00, 1, '#16a34a'),
  ('600099', 'Kolathur',        13.124000, 80.212100, 3.20, 1, '#0284c7'),
  ('600010', 'Kilpauk',         13.078900, 80.241200, 2.80, 1, '#7c3aed'),
  ('600018', 'Alwarpet',        13.033500, 80.254600, 3.00, 1, '#ea580c'),
  ('600028', 'Mandaveli',       13.025800, 80.264000, 3.00, 1, '#db2777');

-- 3. GPS RBAC & Privacy Policy (singleton id=1)
INSERT IGNORE INTO `gps_policy` (
  `id`, `ping_interval_sec`, `retention_days`, `customer_see_on_assigned`,
  `manager_see_active_trail`, `hide_off_duty_riders`, `admin_break_glass`,
  `prominent_disclosure_enabled`
) VALUES (1, 5, 30, 1, 1, 1, 0, 1);

-- 4. Bootstrap Super Admin Account (Argon2id hash for Demo@2026 — rotate after login)
INSERT IGNORE INTO `users` (
  `id`, `role`, `full_name`, `email`, `phone`, `password_hash`, `status`,
  `auth_mode`, `vehicle_info`, `is_available`, `pin_zones_json`, `lifetime_delivered`
) VALUES (
  'ADM-01', 'ADMIN', 'Sakthi Admin', 'admin@freshkart-demo.in', '+91 98401 22001',
  '$argon2id$v=19$m=4096,t=2,p=1$QTuhFWIu1wpYXUaYQ61wZA$wh3Xfo1vn80K6Xb0x8VtawqkKgM9oH6rN2LQxHaLca0',
  'Active', 'Email + Password', NULL, 0, NULL, 0
);

-- 5. Categories (8 categories)
INSERT IGNORE INTO `categories` (`id`, `name`, `short_label`, `emoji`, `bg_hex`, `sort_order`, `is_active`) VALUES
  (1, 'Vegetables & Fruits', 'Produce',   '🍅', '#ecfdf5', 1, 1),
  (2, 'Dairy & Bakery',      'Dairy',     '🥛', '#eff6ff', 2, 1),
  (3, 'Staples & Rice',      'Staples',   '🌾', '#fefce8', 3, 1),
  (4, 'Beverages',           'Beverages', '☕', '#f5f3ff', 4, 1),
  (5, 'Snacks',              'Snacks',    '🍪', '#fff7ed', 5, 1),
  (6, 'Household Care',      'Home Care', '🧽', '#f0fdfa', 6, 1),
  (7, 'Imported Gourmet',    'Imported',  '🥑', '#fdf2f8', 7, 1),
  (8, 'Personal Care',       'Personal',  '🧼', '#f8fafc', 8, 1);

-- 6. Products Catalog (14 SKUs — clean production start, units_sold = 0)
INSERT IGNORE INTO `products` (
  `id`, `sku`, `name`, `category_id`, `unit`, `mrp`, `selling_price`,
  `in_stock`, `is_imported`, `country_of_origin`, `tax_mode`,
  `emoji`, `tint_hex`, `description`, `units_sold`
) VALUES
  ('PRD-001', 'FK-VEG-01', 'Organic Tomato (Country)',     1, '1 kg',      68.00,  54.00, 1, 0, 'India', 'Inclusive (GST)', '🍅', '#fee2e2', 'Farm-fresh country tomatoes harvested daily from Oddanchatram.', 0),
  ('PRD-002', 'FK-VEG-02', 'Fresh Small Onion (Sambar)',   1, '500 g',     65.00,  52.00, 1, 0, 'India', 'Inclusive (GST)', '🧅', '#fce7f3', 'Hand-sorted shallots ideal for traditional Tamil Nadu sambar.', 0),
  ('PRD-003', 'FK-DRY-01', 'Aavin Full Cream Milk',        2, '500 ml',    30.00,  30.00, 1, 0, 'India', 'Inclusive (GST)', '🥛', '#dbeafe', 'Fresh pasteurised full cream milk delivered chilled every morning.', 0),
  ('PRD-004', 'FK-DRY-02', 'Amul Butter Pasteurised',      2, '100 g',     60.00,  58.00, 1, 0, 'India', 'Inclusive (GST)', '🧈', '#fef9c3', 'Classic salted table butter.', 0),
  ('PRD-005', 'FK-STP-01', 'Ponni Boiled Rice Premium',    3, '5 kg',     385.00, 349.00, 1, 0, 'India', 'Inclusive (GST)', '🌾', '#fef3c7', 'Aged Cauvery delta Ponni boiled rice, soft and aromatic.', 0),
  ('PRD-006', 'FK-STP-02', 'Idhayam Gingelly Oil',         3, '1 L',      420.00, 389.00, 1, 0, 'India', 'Inclusive (GST)', '🫗', '#ffedd5', 'Cold-pressed sesame gingelly oil in food-grade pouch.', 0),
  ('PRD-007', 'FK-STP-03', 'Tata Salt Vacuum Evaporated',  3, '1 kg',      28.00,  27.00, 1, 0, 'India', 'Inclusive (GST)', '🧂', '#f1f5f9', 'Iodised vacuum-evaporated free-flowing kitchen salt.', 0),
  ('PRD-008', 'FK-BEV-01', 'Bru Instant Coffee Jar',       4, '100 g',    210.00, 185.00, 1, 0, 'India', 'Inclusive (GST)', '☕', '#ede9fe', 'Rich roasted South Indian coffee-chicory instant blend.', 0),
  ('PRD-009', 'FK-SNK-01', 'Britannia Good Day Cashew',    5, '200 g',     45.00,  40.00, 1, 0, 'India', 'Inclusive (GST)', '🍪', '#ffedd5', 'Crunchy butter cookies loaded with roasted cashew bits.', 0),
  ('PRD-010', 'FK-HHC-01', 'Vim Dishwash Gel Lemon',       6, '500 ml',   135.00, 118.00, 1, 0, 'India', 'Inclusive (GST)', '🍋', '#ecfccb', 'Concentrated lemon dishwash gel.', 0),
  ('PRD-011', 'FK-IMP-01', 'Extra Virgin Olive Oil',       7, '500 ml',   899.00, 780.00, 1, 1, 'Spain', 'Inclusive (GST)', '🫒', '#dcfce7', 'Cold-extracted Spanish extra virgin olive oil (Rule 6(10A) origin declared).', 0),
  ('PRD-012', 'FK-IMP-02', 'Hass Avocados (Pack of 2)',    7, '350 g',    320.00, 275.00, 1, 1, 'Peru',  'Inclusive (GST)', '🥑', '#d1fae5', 'Creamy imported Hass avocados (Rule 6(10A) origin declared).', 0),
  ('PRD-013', 'FK-PER-01', 'Dove Cream Beauty Bath Bar',   8, '3 x 100 g',195.00, 172.00, 1, 0, 'India', 'Inclusive (GST)', '🧼', '#e0f2fe', 'Mild moisturising cream beauty bathing bar multipack.', 0),
  ('PRD-014', 'FK-VEG-03', 'Tender Coconut (Fresh)',       1, '1 pc',      60.00,  52.00, 1, 0, 'India', 'Inclusive (GST)', '🥥', '#ecfdf5', 'Pollachi green tender coconut.', 0);
