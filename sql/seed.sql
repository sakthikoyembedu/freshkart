-- FreshKart Supermarket — Idempotent Seed Data (MySQL 8.0+)
-- Passwords (Argon2id hashes with unique salts verified against RFC 9106):
--   Admin & Managers : Demo@2026
--   Delivery Partners: Partner@2026
--   Customers        : OTP login (demo OTP 123456 when DEV_MOCK_OTP=true)
-- Re-run backend/scripts/seed_passwords.py anytime to regenerate hashes via pwdlib.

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

-- 2. GPS Zones (5 serviceable Chennai PIN zones)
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

-- 4. Users (1 Admin, 3 Managers, 4 Delivery Partners, 5 Customers)
INSERT IGNORE INTO `users` (
  `id`, `role`, `full_name`, `email`, `phone`, `password_hash`, `status`,
  `auth_mode`, `vehicle_info`, `is_available`, `pin_zones_json`, `lifetime_delivered`
) VALUES
  -- Admin (Demo@2026)
  ('ADM-01', 'ADMIN', 'Sakthi Admin', 'admin@freshkart-demo.in', '+91 98401 22001',
   '$argon2id$v=19$m=4096,t=2,p=1$QTuhFWIu1wpYXUaYQ61wZA$wh3Xfo1vn80K6Xb0x8VtawqkKgM9oH6rN2LQxHaLca0',
   'Active', 'Email + Password', NULL, 0, NULL, 0),

  -- Managers (Demo@2026)
  ('MGR-01', 'MANAGER', 'Priya Sundaram', 'priya.mgr@freshkart-demo.in', '+91 98401 33001',
   '$argon2id$v=19$m=4096,t=2,p=1$YO1IrHAs61XWYQcMhIZXzg$X9X2qh5GhooVOcgQrw67FyMoPjA+hF/InLQ1C5nnKJU',
   'Active', 'Email + Password', NULL, 0, NULL, 0),
  ('MGR-02', 'MANAGER', 'Ramesh Nair', 'ramesh.mgr@freshkart-demo.in', '+91 98401 33002',
   '$argon2id$v=19$m=4096,t=2,p=1$XsnbpBQ9MxIKGE6vQlsghw$cOwpfcUIC2FJwlfpD1kakAracdQXEx5knL2piOsU6hA',
   'Active', 'Email + Password', NULL, 0, NULL, 0),
  ('MGR-03', 'MANAGER', 'Kavya Subramanian', 'kavya.mgr@freshkart-demo.in', '+91 98401 33003',
   '$argon2id$v=19$m=4096,t=2,p=1$9yRxllLnEhBROZrPgtFARQ$VgRiuTxwzzxra5RlpcXykwsXAqwvg8/hut0UEYkFLcs',
   'Inactive', 'Email + Password', NULL, 0, NULL, 0),

  -- Delivery Partners (Partner@2026)
  ('DP-101', 'DELIVERY_PARTNER', 'Arjun Murugan', 'arjun.dp@freshkart-demo.in', '+91 98402 11045',
   '$argon2id$v=19$m=4096,t=2,p=1$M9cl70zswn2KlG/rW/VbnQ$9ee7zs5rYnN/98AtsbmQt61kytBxKrdbu12dIfe9Fv0',
   'Active', 'Phone + Password', 'Two-Wheeler (TN-09-CR-4412)', 1, '["600040","600010"]', 148),
  ('DP-102', 'DELIVERY_PARTNER', 'Prakash Selvam', 'prakash.dp@freshkart-demo.in', '+91 98403 88412',
   '$argon2id$v=19$m=4096,t=2,p=1$80e5Cc1JsJyBOptA2Y+TaA$+rb3EdDAI4tpA5pu63kNZL5lnMWvmVZR+y7yzrfHYY4',
   'Active', 'Phone + Password', 'Two-Wheeler (TN-01-BM-8210)', 1, '["600099","600040"]', 112),
  ('DP-103', 'DELIVERY_PARTNER', 'Dinesh Babu', 'dinesh.dp@freshkart-demo.in', '+91 98405 33921',
   '$argon2id$v=19$m=4096,t=2,p=1$41oZgdNuNxaqB+JWNiYA0Q$S0VFHbUvLHI3mSfKyG48Le77DgjCUXCRDuP2zxtYhDc',
   'Active', 'Phone + Password', 'EV Scooter (TN-07-ED-1109)', 0, '["600028","600018"]', 94),
  ('DP-104', 'DELIVERY_PARTNER', 'Suresh Kumar', 'suresh.dp@freshkart-demo.in', '+91 98407 55102',
   '$argon2id$v=19$m=4096,t=2,p=1$HZWKWpvRwOCwM0AFKJyZ1Q$WfBBxC35GLQty3DyKGNNd2FSmCX8vUaJVrU523X71oc',
   'Deactivated', 'Phone + Password', 'Two-Wheeler (TN-02-AQ-9034)', 0, '["600018"]', 41),

  -- Customers (OTP login; demo OTP 123456)
  ('CUS-201', 'CUSTOMER', 'Lakshmi Narayanan', 'lakshmi.n@mail.in', '+91 98410 22334', NULL,
   'Active', 'OTP', NULL, 0, NULL, 0),
  ('CUS-202', 'CUSTOMER', 'Karthik Rajendran', 'karthik.r@mail.in', '+91 98411 66778', NULL,
   'Active', 'OTP', NULL, 0, NULL, 0),
  ('CUS-203', 'CUSTOMER', 'Meenakshi Iyer', 'meenakshi.i@mail.in', '+91 98412 55441', NULL,
   'Active', 'OTP', NULL, 0, NULL, 0),
  ('CUS-204', 'CUSTOMER', 'Vigneshwaran T', 'vignesh.t@mail.in', '+91 98413 99812', NULL,
   'Active', 'OTP', NULL, 0, NULL, 0),
  ('CUS-205', 'CUSTOMER', 'Anitha Balaji', 'anitha.b@mail.in', '+91 98414 33119', NULL,
   'Deletion Requested', 'OTP', NULL, 0, NULL, 0);

-- 5. Saved Addresses
INSERT IGNORE INTO `addresses` (
  `id`, `user_id`, `label`, `receiver_name`, `phone`, `line1`, `landmark`,
  `city`, `pin`, `lat`, `lng`, `location_scope`, `is_default`
) VALUES
  ('ADR-201-A', 'CUS-201', 'Home', 'Lakshmi Narayanan', '+91 98410 22334',
   'Flat 3B, Shanthi Residency, 11th Main Road, Anna Nagar West', 'Near Thirumangalam Signal',
   'Chennai', '600040', 13.086800, 80.203500, 'fine', 1),
  ('ADR-201-B', 'CUS-201', 'Work', 'Lakshmi Narayanan', '+91 98410 22334',
   'Plot 18, Ambattur Industrial Estate Road, Ambattur', 'Opposite Bus Depot (outside zone)',
   'Chennai', '600058', 13.098200, 80.161400, 'coarse', 0),
  ('ADR-202-A', 'CUS-202', 'Home', 'Karthik Rajendran', '+91 98411 66778',
   'No. 14, Balaji Nagar 2nd Street, Kolathur', 'Near Retteri Junction',
   'Chennai', '600099', 13.124400, 80.211600, 'fine', 1),
  ('ADR-203-A', 'CUS-203', 'Home', 'Meenakshi Iyer', '+91 98412 55441',
   'No. 9, Norton Road, Mandaveli', 'Near Kapaleeshwarar Tank West',
   'Chennai', '600028', 13.025900, 80.264200, 'fine', 1),
  ('ADR-204-A', 'CUS-204', 'Home', 'Vigneshwaran T', '+91 98413 99812',
   'No. 27, TTK Road, Alwarpet', 'Near Crowne Plaza Signal',
   'Chennai', '600018', 13.033800, 80.254400, 'fine', 1),
  ('ADR-205-A', 'CUS-205', 'Home', 'Anitha Balaji', '+91 98414 33119',
   'No. 5, New Avadi Road, Kilpauk', 'Near Kilpauk Medical College',
   'Chennai', '600010', 13.079100, 80.241000, 'coarse', 1);

-- 6. Categories (8 categories)
INSERT IGNORE INTO `categories` (`id`, `name`, `short_label`, `emoji`, `bg_hex`, `sort_order`, `is_active`) VALUES
  (1, 'Vegetables & Fruits', 'Produce',   '🍅', '#ecfdf5', 1, 1),
  (2, 'Dairy & Bakery',      'Dairy',     '🥛', '#eff6ff', 2, 1),
  (3, 'Staples & Rice',      'Staples',   '🌾', '#fefce8', 3, 1),
  (4, 'Beverages',           'Beverages', '☕', '#f5f3ff', 4, 1),
  (5, 'Snacks',              'Snacks',    '🍪', '#fff7ed', 5, 1),
  (6, 'Household Care',      'Home Care', '🧽', '#f0fdfa', 6, 1),
  (7, 'Imported Gourmet',    'Imported',  '🥑', '#fdf2f8', 7, 1),
  (8, 'Personal Care',       'Personal',  '🧼', '#f8fafc', 8, 1);

-- 7. Products (14 SKUs — PRD-001 to PRD-014)
INSERT IGNORE INTO `products` (
  `id`, `sku`, `name`, `category_id`, `unit`, `mrp`, `selling_price`,
  `in_stock`, `is_imported`, `country_of_origin`, `tax_mode`,
  `emoji`, `tint_hex`, `description`, `units_sold`
) VALUES
  ('PRD-001', 'FK-VEG-01', 'Organic Tomato (Country)',     1, '1 kg',      68.00,  54.00, 1, 0, 'India', 'Inclusive (GST)', '🍅', '#fee2e2', 'Farm-fresh country tomatoes harvested daily from Oddanchatram.', 184),
  ('PRD-002', 'FK-VEG-02', 'Fresh Small Onion (Sambar)',   1, '500 g',     65.00,  52.00, 1, 0, 'India', 'Inclusive (GST)', '🧅', '#fce7f3', 'Hand-sorted shallots ideal for traditional Tamil Nadu sambar.', 142),
  ('PRD-003', 'FK-DRY-01', 'Aavin Full Cream Milk',        2, '500 ml',    30.00,  30.00, 1, 0, 'India', 'Inclusive (GST)', '🥛', '#dbeafe', 'Fresh pasteurised full cream milk delivered chilled every morning.', 410),
  ('PRD-004', 'FK-DRY-02', 'Amul Butter Pasteurised',      2, '100 g',     60.00,  58.00, 0, 0, 'India', 'Inclusive (GST)', '🧈', '#fef9c3', 'Classic salted table butter — temporarily out of stock.', 96),
  ('PRD-005', 'FK-STP-01', 'Ponni Boiled Rice Premium',    3, '5 kg',     385.00, 349.00, 1, 0, 'India', 'Inclusive (GST)', '🌾', '#fef3c7', 'Aged Cauvery delta Ponni boiled rice, soft and aromatic.', 265),
  ('PRD-006', 'FK-STP-02', 'Idhayam Gingelly Oil',         3, '1 L',      420.00, 389.00, 1, 0, 'India', 'Inclusive (GST)', '🫗', '#ffedd5', 'Cold-pressed sesame gingelly oil in food-grade pouch.', 178),
  ('PRD-007', 'FK-STP-03', 'Tata Salt Vacuum Evaporated',  3, '1 kg',      28.00,  27.00, 1, 0, 'India', 'Inclusive (GST)', '🧂', '#f1f5f9', 'Iodised vacuum-evaporated free-flowing kitchen salt.', 312),
  ('PRD-008', 'FK-BEV-01', 'Bru Instant Coffee Jar',       4, '100 g',    210.00, 185.00, 1, 0, 'India', 'Inclusive (GST)', '☕', '#ede9fe', 'Rich roasted South Indian coffee-chicory instant blend.', 128),
  ('PRD-009', 'FK-SNK-01', 'Britannia Good Day Cashew',    5, '200 g',     45.00,  40.00, 1, 0, 'India', 'Inclusive (GST)', '🍪', '#ffedd5', 'Crunchy butter cookies loaded with roasted cashew bits.', 204),
  ('PRD-010', 'FK-HHC-01', 'Vim Dishwash Gel Lemon',       6, '500 ml',   135.00, 118.00, 0, 0, 'India', 'Inclusive (GST)', '🍋', '#ecfccb', 'Concentrated lemon dishwash gel — restocking tomorrow.', 74),
  ('PRD-011', 'FK-IMP-01', 'Extra Virgin Olive Oil',       7, '500 ml',   899.00, 780.00, 1, 1, 'Spain', 'Inclusive (GST)', '🫒', '#dcfce7', 'Cold-extracted Spanish extra virgin olive oil (Rule 6(10A) origin declared).', 62),
  ('PRD-012', 'FK-IMP-02', 'Hass Avocados (Pack of 2)',    7, '350 g',    320.00, 275.00, 1, 1, 'Peru',  'Inclusive (GST)', '🥑', '#d1fae5', 'Creamy imported Hass avocados (Rule 6(10A) origin declared).', 58),
  ('PRD-013', 'FK-PER-01', 'Dove Cream Beauty Bath Bar',   8, '3 x 100 g',195.00, 172.00, 1, 0, 'India', 'Inclusive (GST)', '🧼', '#e0f2fe', 'Mild moisturising cream beauty bathing bar multipack.', 119),
  ('PRD-014', 'FK-VEG-03', 'Tender Coconut (Fresh)',       1, '1 pc',      60.00,  52.00, 0, 0, 'India', 'Inclusive (GST)', '🥥', '#ecfdf5', 'Pollachi green tender coconut — sold out for evening slot.', 166);

-- 8. Default Cart for CUS-201 (2x PRD-001, 2x PRD-003, 1x PRD-008)
INSERT IGNORE INTO `carts` (`user_id`) VALUES ('CUS-201');
INSERT IGNORE INTO `cart_items` (`user_id`, `product_id`, `qty`, `snap_price`) VALUES
  ('CUS-201', 'PRD-001', 2, 54.00),
  ('CUS-201', 'PRD-003', 2, 30.00),
  ('CUS-201', 'PRD-008', 1, 185.00);

-- 9. Orders (12 orders, flat ₹25.00 delivery fee verified)
INSERT IGNORE INTO `orders` (
  `id`, `customer_id`, `partner_id`, `status`, `payment_method`, `payment_status`,
  `subtotal`, `delivery_fee`, `grand_total`, `pin`, `address_snapshot_json`, `landmark`,
  `consent_confirmed`, `cancel_reason`, `cod_collected`, `cod_tendered`, `cod_handed_over`,
  `handover_note`, `assigned_at`, `out_for_delivery_at`, `delivered_at`, `created_at`
) VALUES
  ('ORD-2026-1049', 'CUS-204', 'DP-101', 'Out for Delivery', 'Razorpay', 'Captured',
   409.00, 25.00, 434.00, '600010',
   '{"label":"Home","receiver_name":"Vigneshwaran T","phone":"+91 98413 99812","line1":"No. 19, Ormes Road, Kilpauk","city":"Chennai","pin":"600010","lat":13.0789,"lng":80.2412}',
   'Near Kilpauk Water Tank', 1, NULL, 0, 0.00, 0, NULL,
   '2026-12-23 06:20:00', '2026-12-23 06:32:00', NULL, '2026-12-23 06:10:00'),

  ('ORD-2026-1048', 'CUS-201', NULL, 'Confirmed', 'Razorpay', 'Captured',
   798.00, 25.00, 823.00, '600040',
   '{"label":"Home","receiver_name":"Lakshmi Narayanan","phone":"+91 98410 22334","line1":"Flat 3B, Shanthi Residency, 11th Main Road, Anna Nagar West","city":"Chennai","pin":"600040","lat":13.0868,"lng":80.2035}',
   'Near Thirumangalam Signal', 1, NULL, 0, 0.00, 0, NULL,
   NULL, NULL, NULL, '2026-12-23 06:28:00'),

  ('ORD-2026-1047', 'CUS-202', NULL, 'Packing', 'COD', 'Cash Pending',
   928.00, 25.00, 953.00, '600099',
   '{"label":"Home","receiver_name":"Karthik Rajendran","phone":"+91 98411 66778","line1":"No. 14, Balaji Nagar 2nd Street, Kolathur","city":"Chennai","pin":"600099","lat":13.1244,"lng":80.2116}',
   'Near Retteri Junction', 1, NULL, 0, 0.00, 0, NULL,
   NULL, NULL, NULL, '2026-12-23 06:15:00'),

  ('ORD-2026-1046', 'CUS-203', 'DP-103', 'Out for Delivery', 'COD', 'Cash Pending',
   406.00, 25.00, 431.00, '600028',
   '{"label":"Home","receiver_name":"Meenakshi Iyer","phone":"+91 98412 55441","line1":"No. 9, Norton Road, Mandaveli","city":"Chennai","pin":"600028","lat":13.0259,"lng":80.2642}',
   'Near Kapaleeshwarar Tank West', 1, NULL, 0, 0.00, 0, NULL,
   '2026-12-23 06:00:00', '2026-12-23 06:18:00', NULL, '2026-12-23 05:50:00'),

  ('ORD-2026-1045', 'CUS-201', 'DP-101', 'Assigned', 'COD', 'Cash Pending',
   628.00, 25.00, 653.00, '600040',
   '{"label":"Home","receiver_name":"Lakshmi Narayanan","phone":"+91 98410 22334","line1":"Flat 3B, Shanthi Residency, 11th Main Road, Anna Nagar West","city":"Chennai","pin":"600040","lat":13.0868,"lng":80.2035}',
   'Near Thirumangalam Signal', 1, NULL, 0, 0.00, 0, NULL,
   '2026-12-23 06:35:00', NULL, NULL, '2026-12-23 06:05:00'),

  ('ORD-2026-1044', 'CUS-204', 'DP-102', 'Delivered', 'Razorpay', 'Captured',
   870.00, 25.00, 895.00, '600018',
   '{"label":"Home","receiver_name":"Vigneshwaran T","phone":"+91 98413 99812","line1":"No. 27, TTK Road, Alwarpet","city":"Chennai","pin":"600018","lat":13.0338,"lng":80.2544}',
   'Near Crowne Plaza Signal', 1, NULL, 0, 0.00, 0, NULL,
   '2026-12-22 18:10:00', '2026-12-22 18:22:00', '2026-12-22 18:54:00', '2026-12-22 17:55:00'),

  ('ORD-2026-1043', 'CUS-202', NULL, 'Cancelled', 'Razorpay', 'Refund Pending',
   840.00, 25.00, 865.00, '600099',
   '{"label":"Home","receiver_name":"Karthik Rajendran","phone":"+91 98411 66778","line1":"No. 14, Balaji Nagar 2nd Street, Kolathur","city":"Chennai","pin":"600099","lat":13.1244,"lng":80.2116}',
   'Near Retteri Junction', 1, 'Customer cancelled before packing started', 0, 0.00, 0, NULL,
   NULL, NULL, NULL, '2026-12-22 16:40:00'),

  ('ORD-2026-1042', 'CUS-203', 'DP-101', 'Delivered', 'COD', 'Cash Collected',
   606.00, 25.00, 631.00, '600028',
   '{"label":"Home","receiver_name":"Meenakshi Iyer","phone":"+91 98412 55441","line1":"No. 9, Norton Road, Mandaveli","city":"Chennai","pin":"600028","lat":13.0259,"lng":80.2642}',
   'Near Kapaleeshwarar Tank West', 1, NULL, 1, 650.00, 0, 'Pending store desk handover',
   '2026-12-22 14:10:00', '2026-12-22 14:25:00', '2026-12-22 14:58:00', '2026-12-22 13:55:00'),

  ('ORD-2026-1041', 'CUS-205', NULL, 'Payment Pending', 'Razorpay', 'Pending',
   226.00, 25.00, 251.00, '600010',
   '{"label":"Home","receiver_name":"Anitha Balaji","phone":"+91 98414 33119","line1":"No. 5, New Avadi Road, Kilpauk","city":"Chennai","pin":"600010","lat":13.0791,"lng":80.2410}',
   'Near Kilpauk Medical College', 1, NULL, 0, 0.00, 0, NULL,
   NULL, NULL, NULL, '2026-12-22 13:20:00'),

  ('ORD-2026-1039', 'CUS-202', 'DP-101', 'Delivered', 'COD', 'Cash Collected',
   429.00, 25.00, 454.00, '600040',
   '{"label":"Home","receiver_name":"Karthik Rajendran","phone":"+91 98411 66778","line1":"No. 22, 6th Avenue, Anna Nagar West","city":"Chennai","pin":"600040","lat":13.0842,"lng":80.2089}',
   'Near Anna Nagar Tower Park', 1, NULL, 1, 500.00, 1, 'Settled at Store Cash Counter #1',
   '2026-12-21 19:05:00', '2026-12-21 19:18:00', '2026-12-21 19:40:00', '2026-12-21 18:50:00'),

  ('ORD-2026-1036', 'CUS-203', 'DP-101', 'Delivered', 'Razorpay', 'Captured',
   185.00, 25.00, 210.00, '600028',
   '{"label":"Home","receiver_name":"Meenakshi Iyer","phone":"+91 98412 55441","line1":"No. 9, Norton Road, Mandaveli","city":"Chennai","pin":"600028","lat":13.0259,"lng":80.2642}',
   'Near Kapaleeshwarar Tank West', 1, NULL, 0, 0.00, 0, NULL,
   '2026-12-20 11:00:00', '2026-12-20 11:12:00', '2026-12-20 11:45:00', '2026-12-20 10:42:00'),

  ('ORD-2026-1031', 'CUS-201', 'DP-102', 'Cancelled', 'Razorpay', 'Refunded',
   382.00, 25.00, 407.00, '600099',
   '{"label":"Home","receiver_name":"Lakshmi Narayanan","phone":"+91 98410 22334","line1":"No. 3, Paper Mills Road, Kolathur","city":"Chennai","pin":"600099","lat":13.1235,"lng":80.2128}',
   'Near Kolathur Bus Stand', 1, 'Item unavailable during packing', 0, 0.00, 0, NULL,
   '2026-12-19 15:10:00', NULL, NULL, '2026-12-19 14:55:00');

-- 10. Order Items (exact math matches orders.subtotal)
INSERT IGNORE INTO `order_items` (`id`, `order_id`, `product_id`, `product_name_snapshot`, `unit_snapshot`, `qty`, `unit_price_snapshot`, `line_total`, `emoji`) VALUES
  (1,  'ORD-2026-1049', 'PRD-005', 'Ponni Boiled Rice Premium',   '5 kg',      1, 349.00, 349.00, '🌾'),
  (2,  'ORD-2026-1049', 'PRD-003', 'Aavin Full Cream Milk',       '500 ml',    2,  30.00,  60.00, '🥛'),

  (3,  'ORD-2026-1048', 'PRD-005', 'Ponni Boiled Rice Premium',   '5 kg',      1, 349.00, 349.00, '🌾'),
  (4,  'ORD-2026-1048', 'PRD-006', 'Idhayam Gingelly Oil',        '1 L',       1, 389.00, 389.00, '🫗'),
  (5,  'ORD-2026-1048', 'PRD-003', 'Aavin Full Cream Milk',       '500 ml',    2,  30.00,  60.00, '🥛'),

  (6,  'ORD-2026-1047', 'PRD-011', 'Extra Virgin Olive Oil',      '500 ml',    1, 780.00, 780.00, '🫒'),
  (7,  'ORD-2026-1047', 'PRD-001', 'Organic Tomato (Country)',    '1 kg',      2,  54.00, 108.00, '🍅'),
  (8,  'ORD-2026-1047', 'PRD-009', 'Britannia Good Day Cashew',   '200 g',     1,  40.00,  40.00, '🍪'),

  (9,  'ORD-2026-1046', 'PRD-012', 'Hass Avocados (Pack of 2)',   '350 g',     1, 275.00, 275.00, '🥑'),
  (10, 'ORD-2026-1046', 'PRD-002', 'Fresh Small Onion (Sambar)',  '500 g',     2,  52.00, 104.00, '🧅'),
  (11, 'ORD-2026-1046', 'PRD-007', 'Tata Salt Vacuum Evaporated', '1 kg',      1,  27.00,  27.00, '🧂'),

  (12, 'ORD-2026-1045', 'PRD-006', 'Idhayam Gingelly Oil',        '1 L',       1, 389.00, 389.00, '🫗'),
  (13, 'ORD-2026-1045', 'PRD-008', 'Bru Instant Coffee Jar',      '100 g',     1, 185.00, 185.00, '☕'),
  (14, 'ORD-2026-1045', 'PRD-001', 'Organic Tomato (Country)',    '1 kg',      1,  54.00,  54.00, '🍅'),

  (15, 'ORD-2026-1044', 'PRD-005', 'Ponni Boiled Rice Premium',   '5 kg',      2, 349.00, 698.00, '🌾'),
  (16, 'ORD-2026-1044', 'PRD-013', 'Dove Cream Beauty Bath Bar',  '3 x 100 g', 1, 172.00, 172.00, '🧼'),

  (17, 'ORD-2026-1043', 'PRD-011', 'Extra Virgin Olive Oil',      '500 ml',    1, 780.00, 780.00, '🫒'),
  (18, 'ORD-2026-1043', 'PRD-003', 'Aavin Full Cream Milk',       '500 ml',    2,  30.00,  60.00, '🥛'),

  (19, 'ORD-2026-1042', 'PRD-002', 'Fresh Small Onion (Sambar)',  '500 g',     3,  52.00, 156.00, '🧅'),
  (20, 'ORD-2026-1042', 'PRD-008', 'Bru Instant Coffee Jar',      '100 g',     2, 185.00, 370.00, '☕'),
  (21, 'ORD-2026-1042', 'PRD-009', 'Britannia Good Day Cashew',   '200 g',     2,  40.00,  80.00, '🍪'),

  (22, 'ORD-2026-1041', 'PRD-007', 'Tata Salt Vacuum Evaporated', '1 kg',      2,  27.00,  54.00, '🧂'),
  (23, 'ORD-2026-1041', 'PRD-013', 'Dove Cream Beauty Bath Bar',  '3 x 100 g', 1, 172.00, 172.00, '🧼'),

  (24, 'ORD-2026-1039', 'PRD-005', 'Ponni Boiled Rice Premium',   '5 kg',      1, 349.00, 349.00, '🌾'),
  (25, 'ORD-2026-1039', 'PRD-009', 'Britannia Good Day Cashew',   '200 g',     2,  40.00,  80.00, '🍪'),

  (26, 'ORD-2026-1036', 'PRD-008', 'Bru Instant Coffee Jar',      '100 g',     1, 185.00, 185.00, '☕'),

  (27, 'ORD-2026-1031', 'PRD-009', 'Britannia Good Day Cashew',   '200 g',     2,  40.00,  80.00, '🍪'),
  (28, 'ORD-2026-1031', 'PRD-007', 'Tata Salt Vacuum Evaporated', '1 kg',      1,  27.00,  27.00, '🧂'),
  (29, 'ORD-2026-1031', 'PRD-012', 'Hass Avocados (Pack of 2)',   '350 g',     1, 275.00, 275.00, '🥑');

-- 11. Order Status History
INSERT IGNORE INTO `order_status_history` (`id`, `order_id`, `status`, `actor_id`, `actor_label`, `note`, `created_at`) VALUES
  (1,  'ORD-2026-1049', 'Confirmed',        'CUS-204', 'Vigneshwaran T',   'Razorpay payment captured',              '2026-12-23 06:10:00'),
  (2,  'ORD-2026-1049', 'Packing',          'MGR-01',  'Priya Sundaram',   'Items packed & cold bag sealed',         '2026-12-23 06:15:00'),
  (3,  'ORD-2026-1049', 'Assigned',         'MGR-01',  'Priya Sundaram',   'Assigned to Arjun Murugan (DP-101)',     '2026-12-23 06:20:00'),
  (4,  'ORD-2026-1049', 'Out for Delivery', 'DP-101',  'Arjun Murugan',    'Dispatched from Anna Nagar West Hub',    '2026-12-23 06:32:00'),
  (5,  'ORD-2026-1048', 'Confirmed',        'CUS-201', 'Lakshmi Narayanan','Razorpay webhook verified',              '2026-12-23 06:28:00'),
  (6,  'ORD-2026-1047', 'Confirmed',        'CUS-202', 'Karthik Rajendran','COD order placed with consent',          '2026-12-23 06:15:00'),
  (7,  'ORD-2026-1047', 'Packing',          'MGR-01',  'Priya Sundaram',   'Picking produce & olive oil',            '2026-12-23 06:22:00'),
  (8,  'ORD-2026-1046', 'Assigned',         'MGR-02',  'Ramesh Nair',      'Assigned to Dinesh Babu (DP-103)',       '2026-12-23 06:00:00'),
  (9,  'ORD-2026-1046', 'Out for Delivery', 'DP-103',  'Dinesh Babu',      'En route to Mandaveli via Luz Corner',   '2026-12-23 06:18:00'),
  (10, 'ORD-2026-1045', 'Assigned',         'MGR-01',  'Priya Sundaram',   'Queued for Arjun Murugan (DP-101)',      '2026-12-23 06:35:00'),
  (11, 'ORD-2026-1044', 'Delivered',        'DP-102',  'Prakash Selvam',   'Prepaid order delivered at doorstep',    '2026-12-22 18:54:00'),
  (12, 'ORD-2026-1043', 'Cancelled',        'CUS-202', 'Karthik Rajendran','Cancelled before packing',               '2026-12-22 16:48:00'),
  (13, 'ORD-2026-1042', 'Delivered',        'DP-101',  'Arjun Murugan',    'COD cash ₹650 collected (change ₹19)',   '2026-12-22 14:58:00'),
  (14, 'ORD-2026-1041', 'Payment Pending',  'CUS-205', 'Anitha Balaji',    'Awaiting Razorpay payment completion',   '2026-12-22 13:20:00'),
  (15, 'ORD-2026-1039', 'Delivered',        'DP-101',  'Arjun Murugan',    'COD cash ₹500 collected & handed over',  '2026-12-21 19:40:00'),
  (16, 'ORD-2026-1036', 'Delivered',        'DP-101',  'Arjun Murugan',    'Delivered; later partial refund REF-401','2026-12-20 11:45:00'),
  (17, 'ORD-2026-1031', 'Cancelled',        'MGR-01',  'Priya Sundaram',   'Cancelled; full refund REF-400 issued',  '2026-12-19 15:25:00');

-- 12. Payments
INSERT IGNORE INTO `payments` (
  `id`, `order_id`, `method`, `gateway_order_id`, `gateway_payment_id`,
  `amount`, `status`, `webhook_verified`, `cod_verified`
) VALUES
  ('PAY-1049', 'ORD-2026-1049', 'Razorpay', 'order_FK1049', 'pay_FK1049cap', 434.00, 'Captured',       'Verified', NULL),
  ('PAY-1048', 'ORD-2026-1048', 'Razorpay', 'order_FK1048', 'pay_FK1048cap', 823.00, 'Captured',       'Verified', NULL),
  ('PAY-1047', 'ORD-2026-1047', 'COD',      NULL,           NULL,            953.00, 'Cash Pending',   'N/A',      0),
  ('PAY-1046', 'ORD-2026-1046', 'COD',      NULL,           NULL,            431.00, 'Cash Pending',   'N/A',      0),
  ('PAY-1045', 'ORD-2026-1045', 'COD',      NULL,           NULL,            653.00, 'Cash Pending',   'N/A',      0),
  ('PAY-1044', 'ORD-2026-1044', 'Razorpay', 'order_FK1044', 'pay_FK1044cap', 895.00, 'Captured',       'Verified', NULL),
  ('PAY-1043', 'ORD-2026-1043', 'Razorpay', 'order_FK1043', 'pay_FK1043cap', 865.00, 'Refund Pending', 'Verified', NULL),
  ('PAY-1042', 'ORD-2026-1042', 'COD',      NULL,           NULL,            631.00, 'Cash Collected', 'N/A',      1),
  ('PAY-1041', 'ORD-2026-1041', 'Razorpay', 'order_FK1041', NULL,            251.00, 'Pending',        'Pending',  NULL),
  ('PAY-1039', 'ORD-2026-1039', 'COD',      NULL,           NULL,            454.00, 'Cash Collected', 'N/A',      1),
  ('PAY-1036', 'ORD-2026-1036', 'Razorpay', 'order_FK1036', 'pay_FK1036cap', 210.00, 'Captured',       'Verified', NULL),
  ('PAY-1031', 'ORD-2026-1031', 'Razorpay', 'order_FK1031', 'pay_FK1031cap', 407.00, 'Refunded',       'Verified', NULL);

-- 13. Webhook Events (includes 1 verified, 1 duplicate ignored, 1 invalid signature)
INSERT IGNORE INTO `webhook_events` (`id`, `event_id`, `event_type`, `order_id`, `signature_valid`, `outcome`, `payload_json`, `received_at`) VALUES
  (1, 'evt_fk_1049_cap', 'payment.captured', 'ORD-2026-1049', 1, 'processed',
   '{"event":"payment.captured","order_id":"ORD-2026-1049","amount_paise":43400}', '2026-12-23 06:10:05'),
  (2, 'evt_fk_1048_cap', 'payment.captured', 'ORD-2026-1048', 1, 'duplicate_ignored',
   '{"event":"payment.captured","order_id":"ORD-2026-1048","amount_paise":82300,"note":"duplicate replay ignored"}', '2026-12-23 06:28:19'),
  (3, 'evt_fk_bad_sig_9', 'payment.captured', 'ORD-2026-1041', 0, 'invalid_signature_rejected',
   '{"event":"payment.captured","order_id":"ORD-2026-1041","tampered":true}', '2026-12-22 13:24:11');

-- 14. Refunds (REF-402 Failed, REF-401 Completed Partial, REF-400 Completed Full)
INSERT IGNORE INTO `refunds` (
  `id`, `order_id`, `payment_id`, `customer_name`, `amount`, `refund_type`,
  `reason`, `idempotency_key`, `razorpay_refund_id`, `status`
) VALUES
  ('REF-402', 'ORD-2026-1043', 'PAY-1043', 'Karthik Rajendran', 865.00, 'Full',
   'Cancelled before packing — gateway timeout on first attempt',
   'rfnd_idem_ORD-2026-1043_full', NULL, 'Failed'),
  ('REF-401', 'ORD-2026-1036', 'PAY-1036', 'Meenakshi Iyer', 185.00, 'Partial',
   'Bru Coffee jar seal damaged during transit (excluding ₹25 delivery fee)',
   'rfnd_idem_ORD-2026-1036_part1', 'rfnd_FK401ok', 'Completed'),
  ('REF-400', 'ORD-2026-1031', 'PAY-1031', 'Lakshmi Narayanan', 407.00, 'Full',
   'Order cancelled due to avocado stockout',
   'rfnd_idem_ORD-2026-1031_full', 'rfnd_FK400ok', 'Completed');

-- 15. GPS Breadcrumb History (active & delivered Chennai routes)
INSERT IGNORE INTO `gps_locations` (`id`, `partner_id`, `order_id`, `lat`, `lng`, `speed_kmph`, `accuracy_m`, `heading_deg`, `battery_pct`, `signal_label`, `recorded_at`) VALUES
  -- DP-101 active route ORD-2026-1049 (Anna Nagar West -> Kilpauk)
  (1,  'DP-101', 'ORD-2026-1049', 13.085000, 80.210100, 18.0, 6.5,  96.0, 88, '4G Strong', '2026-12-23 06:32:00'),
  (2,  'DP-101', 'ORD-2026-1049', 13.084600, 80.216800, 26.5, 5.8,  98.0, 87, '4G Strong', '2026-12-23 06:35:00'),
  (3,  'DP-101', 'ORD-2026-1049', 13.083500, 80.223400, 24.0, 6.2, 102.0, 87, '4G Strong', '2026-12-23 06:38:00'),
  (4,  'DP-101', 'ORD-2026-1049', 13.081900, 80.229800, 21.4, 5.5, 108.0, 86, '4G Strong', '2026-12-23 06:41:00'),

  -- DP-102 on-duty standby near Kolathur
  (5,  'DP-102', NULL,            13.096200, 80.211800, 0.0,  7.0,   0.0, 92, '4G Strong', '2026-12-23 06:40:00'),

  -- DP-103 active route ORD-2026-1046 (Anna Nagar -> Mandaveli)
  (6,  'DP-103', 'ORD-2026-1046', 13.063000, 80.236000, 22.0, 7.2, 145.0, 74, '4G Good',   '2026-12-23 06:26:00'),
  (7,  'DP-103', 'ORD-2026-1046', 13.047200, 80.249800, 19.5, 6.8, 152.0, 73, '4G Good',   '2026-12-23 06:34:00'),
  (8,  'DP-103', 'ORD-2026-1046', 13.034500, 80.258100, 16.0, 6.1, 148.0, 72, '4G Strong', '2026-12-23 06:41:00'),

  -- DP-102 delivered archive ORD-2026-1044 (Anna Nagar -> Alwarpet)
  (9,  'DP-102', 'ORD-2026-1044', 13.085000, 80.210100, 20.0, 6.0, 130.0, 95, '4G Strong', '2026-12-22 18:22:00'),
  (10, 'DP-102', 'ORD-2026-1044', 13.068000, 80.228500, 28.0, 5.4, 135.0, 94, '4G Strong', '2026-12-22 18:32:00'),
  (11, 'DP-102', 'ORD-2026-1044', 13.049000, 80.244200, 25.0, 5.9, 140.0, 93, '4G Strong', '2026-12-22 18:43:00'),
  (12, 'DP-102', 'ORD-2026-1044', 13.033800, 80.254400,  0.0, 5.0, 140.0, 92, '4G Strong', '2026-12-22 18:54:00'),

  -- DP-101 delivered archive ORD-2026-1042 (Anna Nagar -> Mandaveli)
  (13, 'DP-101', 'ORD-2026-1042', 13.085000, 80.210100, 21.0, 6.2, 138.0, 90, '4G Strong', '2026-12-22 14:25:00'),
  (14, 'DP-101', 'ORD-2026-1042', 13.058000, 80.239000, 26.0, 6.0, 142.0, 89, '4G Strong', '2026-12-22 14:40:00'),
  (15, 'DP-101', 'ORD-2026-1042', 13.025900, 80.264200,  0.0, 5.2, 145.0, 88, '4G Strong', '2026-12-22 14:58:00');

-- 16. Partner Shift Logs
INSERT IGNORE INTO `partner_shift_logs` (`id`, `partner_id`, `event_text`, `is_available`, `gps_broadcast_active`, `created_at`) VALUES
  (1, 'DP-101', 'Checked in for morning shift (Anna Nagar Hub)', 1, 1, '2026-12-23 06:00:00'),
  (2, 'DP-102', 'Checked in for morning shift (Kolathur zone)',  1, 1, '2026-12-23 06:05:00'),
  (3, 'DP-103', 'Paused shift after pickup — active order in transit', 0, 1, '2026-12-23 06:20:00'),
  (4, 'DP-104', 'Account deactivated by Admin', 0, 0, '2026-12-20 09:00:00');

-- 17. Delivery Issue Sample
INSERT IGNORE INTO `delivery_issues` (`id`, `order_id`, `partner_id`, `issue_type`, `details`, `created_at`) VALUES
  (1, 'ORD-2026-1046', 'DP-103', 'Traffic Delay', 'Heavy congestion near Music Academy signal; +6 min ETA.', '2026-12-23 06:36:00');

-- 18. Notifications
INSERT IGNORE INTO `notifications` (`id`, `user_id`, `target_role`, `order_id`, `title`, `body`, `is_read`, `created_at`) VALUES
  ('NTF-001', 'CUS-204', 'CUSTOMER',         'ORD-2026-1049', 'Out for Delivery', 'Arjun Murugan is on the way with your FreshKart order ORD-2026-1049.', 0, '2026-12-23 06:32:00'),
  ('NTF-002', 'CUS-201', 'CUSTOMER',         'ORD-2026-1048', 'Order Confirmed',  'Payment of ₹823.00 verified. Packing begins shortly.', 0, '2026-12-23 06:28:00'),
  ('NTF-003', NULL,      'MANAGER',          'ORD-2026-1046', 'Traffic Delay Alert', 'DP-103 reported congestion near Music Academy on ORD-2026-1046.', 0, '2026-12-23 06:36:00'),
  ('NTF-004', NULL,      'ADMIN',            'ORD-2026-1043', 'Refund Failed',    'REF-402 (₹865.00) failed due to gateway timeout. Retry idempotently.', 0, '2026-12-22 16:50:00'),
  ('NTF-005', 'DP-101',  'DELIVERY_PARTNER', 'ORD-2026-1045', 'New Order Assigned','ORD-2026-1045 (COD ₹653.00) queued for Anna Nagar West.', 0, '2026-12-23 06:35:00');

-- 19. Audit Logs
INSERT IGNORE INTO `audit_logs` (`id`, `actor_name`, `actor_role`, `action`, `entity`, `old_value`, `new_value`, `channel`, `created_at`) VALUES
  ('AUD-001', 'Sakthi Admin',   'ADMIN',   'GPS_POLICY_INIT',     'gps_policy:1',    NULL,          'hide_off_duty=1,break_glass=0', 'System',  '2026-12-19 09:00:00'),
  ('AUD-002', 'Sakthi Admin',   'ADMIN',   'PARTNER_DEACTIVATED', 'user:DP-104',     'Active',      'Deactivated',                   'Admin UI','2026-12-20 09:00:00'),
  ('AUD-003', 'Sakthi Admin',   'ADMIN',   'REFUND_COMPLETED',    'refund:REF-400',  'Pending',     'Completed (₹407.00 Full)',      'Admin UI','2026-12-19 15:28:00'),
  ('AUD-004', 'Sakthi Admin',   'ADMIN',   'REFUND_COMPLETED',    'refund:REF-401',  'Pending',     'Completed (₹185.00 Partial)',   'Admin UI','2026-12-20 13:10:00'),
  ('AUD-005', 'Anitha Balaji',  'CUSTOMER','DPDP_DELETE_REQUEST', 'user:CUS-205',    'Active',      'Deletion Requested',            'API',     '2026-12-22 14:00:00'),
  ('AUD-006', 'Priya Sundaram', 'MANAGER', 'ORDER_ASSIGNED',      'order:ORD-2026-1049', 'Packing', 'Assigned -> DP-101',            'Manager', '2026-12-23 06:20:00');
