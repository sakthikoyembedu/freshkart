-- FreshKart Supermarket — MySQL 8.0+ Database Schema
-- Single-store supermarket management, ordering, delivery, and live GPS tracking
-- Charset: utf8mb4 / utf8mb4_unicode_ci | Engine: InnoDB | Currency: DECIMAL(10,2) INR

CREATE DATABASE IF NOT EXISTS `freshkart_db`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `freshkart_db`;

-- 1. Store settings (singleton row id = 1)
CREATE TABLE IF NOT EXISTS `store_settings` (
  `id` INT NOT NULL,
  `store_name` VARCHAR(120) NOT NULL,
  `store_address` VARCHAR(255) NOT NULL,
  `hub_lat` DECIMAL(9,6) NOT NULL,
  `hub_lng` DECIMAL(9,6) NOT NULL,
  `flat_delivery_fee` DECIMAL(10,2) NOT NULL DEFAULT 25.00,
  `min_order_value` DECIMAL(10,2) NOT NULL DEFAULT 150.00,
  `cancellation_cutoff` VARCHAR(32) NOT NULL DEFAULT 'Packing',
  `max_orders_per_partner` INT NOT NULL DEFAULT 2,
  `tax_display` VARCHAR(64) NOT NULL DEFAULT 'Inclusive of all taxes (GST)',
  `partial_refunds` TINYINT(1) NOT NULL DEFAULT 1,
  `store_hours` VARCHAR(64) NOT NULL DEFAULT '07:00 AM - 10:00 PM',
  `staff_auth_mode` VARCHAR(32) NOT NULL DEFAULT 'Email + Password',
  `fssai_license` VARCHAR(32) NOT NULL,
  `grievance_officer` VARCHAR(120) NOT NULL,
  `grievance_email` VARCHAR(120) NOT NULL,
  `grievance_phone` VARCHAR(24) NOT NULL,
  `privacy_url` VARCHAR(255) NOT NULL,
  `terms_url` VARCHAR(255) NOT NULL,
  `refund_policy_url` VARCHAR(255) NOT NULL,
  `delete_account_url` VARCHAR(255) NOT NULL,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. GPS serviceable geofence zones
CREATE TABLE IF NOT EXISTS `gps_zones` (
  `pin` VARCHAR(6) NOT NULL,
  `label` VARCHAR(80) NOT NULL,
  `center_lat` DECIMAL(9,6) NOT NULL,
  `center_lng` DECIMAL(9,6) NOT NULL,
  `radius_km` DECIMAL(5,2) NOT NULL DEFAULT 3.00,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `color_hex` VARCHAR(12) NOT NULL DEFAULT '#16a34a',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`pin`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. GPS RBAC & privacy policy (singleton row id = 1)
CREATE TABLE IF NOT EXISTS `gps_policy` (
  `id` INT NOT NULL,
  `ping_interval_sec` INT NOT NULL DEFAULT 5,
  `retention_days` INT NOT NULL DEFAULT 30,
  `customer_see_on_assigned` TINYINT(1) NOT NULL DEFAULT 1,
  `manager_see_active_trail` TINYINT(1) NOT NULL DEFAULT 1,
  `hide_off_duty_riders` TINYINT(1) NOT NULL DEFAULT 1,
  `admin_break_glass` TINYINT(1) NOT NULL DEFAULT 0,
  `prominent_disclosure_enabled` TINYINT(1) NOT NULL DEFAULT 1,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Users across all 4 roles
CREATE TABLE IF NOT EXISTS `users` (
  `id` VARCHAR(32) NOT NULL,
  `role` ENUM('ADMIN','MANAGER','DELIVERY_PARTNER','CUSTOMER') NOT NULL,
  `full_name` VARCHAR(120) NOT NULL,
  `email` VARCHAR(160) NULL,
  `phone` VARCHAR(24) NOT NULL,
  `password_hash` VARCHAR(255) NULL,
  `status` ENUM('Active','Inactive','Deactivated','Deletion Requested') NOT NULL DEFAULT 'Active',
  `auth_mode` VARCHAR(40) NOT NULL DEFAULT 'OTP',
  `vehicle_info` VARCHAR(120) NULL,
  `is_available` TINYINT(1) NOT NULL DEFAULT 0,
  `pin_zones_json` JSON NULL,
  `lifetime_delivered` INT NOT NULL DEFAULT 0,
  `last_login_at` DATETIME NULL,
  `fcm_token` VARCHAR(255) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_users_email` (`email`),
  UNIQUE KEY `uq_users_phone` (`phone`),
  KEY `idx_users_role_status` (`role`, `status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. OTP verification challenges (hashed OTP storage)
CREATE TABLE IF NOT EXISTS `otp_verifications` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `phone` VARCHAR(24) NOT NULL,
  `otp_hash` VARCHAR(128) NOT NULL,
  `expires_at` DATETIME NOT NULL,
  `attempts` INT NOT NULL DEFAULT 0,
  `verified` TINYINT(1) NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_otp_phone_created` (`phone`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Saved customer addresses
CREATE TABLE IF NOT EXISTS `addresses` (
  `id` VARCHAR(32) NOT NULL,
  `user_id` VARCHAR(32) NOT NULL,
  `label` VARCHAR(40) NOT NULL,
  `receiver_name` VARCHAR(120) NOT NULL,
  `phone` VARCHAR(24) NOT NULL,
  `line1` VARCHAR(255) NOT NULL,
  `landmark` VARCHAR(160) NULL,
  `city` VARCHAR(64) NOT NULL DEFAULT 'Chennai',
  `pin` VARCHAR(6) NOT NULL,
  `lat` DECIMAL(9,6) NULL,
  `lng` DECIMAL(9,6) NULL,
  `location_scope` ENUM('none','coarse','fine') NOT NULL DEFAULT 'none',
  `is_default` TINYINT(1) NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_addresses_user` (`user_id`),
  CONSTRAINT `fk_addresses_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. Product categories
CREATE TABLE IF NOT EXISTS `categories` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(80) NOT NULL,
  `short_label` VARCHAR(40) NOT NULL,
  `emoji` VARCHAR(16) NOT NULL DEFAULT '🛒',
  `bg_hex` VARCHAR(12) NOT NULL DEFAULT '#ecfdf5',
  `sort_order` INT NOT NULL DEFAULT 0,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_categories_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 8. Products catalog (includes Legal Metrology Rule 6(10A) origin fields)
CREATE TABLE IF NOT EXISTS `products` (
  `id` VARCHAR(32) NOT NULL,
  `sku` VARCHAR(40) NOT NULL,
  `name` VARCHAR(160) NOT NULL,
  `category_id` INT NOT NULL,
  `unit` VARCHAR(40) NOT NULL,
  `mrp` DECIMAL(10,2) NOT NULL,
  `selling_price` DECIMAL(10,2) NOT NULL,
  `in_stock` TINYINT(1) NOT NULL DEFAULT 1,
  `is_imported` TINYINT(1) NOT NULL DEFAULT 0,
  `country_of_origin` VARCHAR(64) NOT NULL DEFAULT 'India',
  `tax_mode` VARCHAR(32) NOT NULL DEFAULT 'Inclusive (GST)',
  `emoji` VARCHAR(16) NOT NULL DEFAULT '📦',
  `tint_hex` VARCHAR(12) NOT NULL DEFAULT '#f1f5f9',
  `image_url` VARCHAR(512) NULL,
  `description` TEXT NULL,
  `units_sold` INT NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_products_sku` (`sku`),
  KEY `idx_products_cat_stock` (`category_id`, `in_stock`),
  KEY `idx_products_imported` (`is_imported`, `country_of_origin`),
  CONSTRAINT `fk_products_category` FOREIGN KEY (`category_id`) REFERENCES `categories` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 9. Persistent customer carts
CREATE TABLE IF NOT EXISTS `carts` (
  `user_id` VARCHAR(32) NOT NULL,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`user_id`),
  CONSTRAINT `fk_carts_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 10. Cart line items
CREATE TABLE IF NOT EXISTS `cart_items` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `user_id` VARCHAR(32) NOT NULL,
  `product_id` VARCHAR(32) NOT NULL,
  `qty` INT NOT NULL DEFAULT 1,
  `snap_price` DECIMAL(10,2) NOT NULL,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_cart_user_product` (`user_id`, `product_id`),
  KEY `idx_cart_items_product` (`product_id`),
  CONSTRAINT `fk_cart_items_cart` FOREIGN KEY (`user_id`) REFERENCES `carts` (`user_id`) ON DELETE CASCADE,
  CONSTRAINT `fk_cart_items_product` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 11. Orders (with immutable checkout address snapshot & COD cash gate fields)
CREATE TABLE IF NOT EXISTS `orders` (
  `id` VARCHAR(32) NOT NULL,
  `customer_id` VARCHAR(32) NOT NULL,
  `partner_id` VARCHAR(32) NULL,
  `status` ENUM('Payment Pending','Confirmed','Packing','Assigned','Out for Delivery','Delivered','Cancelled') NOT NULL DEFAULT 'Payment Pending',
  `payment_method` ENUM('Razorpay','COD') NOT NULL,
  `payment_status` VARCHAR(48) NOT NULL DEFAULT 'Pending',
  `subtotal` DECIMAL(10,2) NOT NULL,
  `delivery_fee` DECIMAL(10,2) NOT NULL DEFAULT 25.00,
  `grand_total` DECIMAL(10,2) NOT NULL,
  `pin` VARCHAR(6) NOT NULL,
  `address_snapshot_json` JSON NOT NULL,
  `landmark` VARCHAR(160) NULL,
  `consent_confirmed` TINYINT(1) NOT NULL DEFAULT 0,
  `cancel_reason` VARCHAR(255) NULL,
  `cod_collected` TINYINT(1) NOT NULL DEFAULT 0,
  `cod_tendered` DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  `cod_handed_over` TINYINT(1) NOT NULL DEFAULT 0,
  `handover_note` VARCHAR(255) NULL,
  `assigned_at` DATETIME NULL,
  `out_for_delivery_at` DATETIME NULL,
  `delivered_at` DATETIME NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_orders_customer` (`customer_id`, `created_at`),
  KEY `idx_orders_partner_status` (`partner_id`, `status`),
  KEY `idx_orders_status_created` (`status`, `created_at`),
  KEY `idx_orders_pin` (`pin`),
  CONSTRAINT `fk_orders_customer` FOREIGN KEY (`customer_id`) REFERENCES `users` (`id`),
  CONSTRAINT `fk_orders_partner` FOREIGN KEY (`partner_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 12. Order line items (immutable price & name snapshots)
CREATE TABLE IF NOT EXISTS `order_items` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `order_id` VARCHAR(32) NOT NULL,
  `product_id` VARCHAR(32) NULL,
  `product_name_snapshot` VARCHAR(160) NOT NULL,
  `unit_snapshot` VARCHAR(40) NOT NULL,
  `qty` INT NOT NULL,
  `unit_price_snapshot` DECIMAL(10,2) NOT NULL,
  `line_total` DECIMAL(10,2) NOT NULL,
  `emoji` VARCHAR(16) NOT NULL DEFAULT '📦',
  PRIMARY KEY (`id`),
  KEY `idx_order_items_order` (`order_id`),
  CONSTRAINT `fk_order_items_order` FOREIGN KEY (`order_id`) REFERENCES `orders` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_order_items_product` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 13. Order status transition timeline
CREATE TABLE IF NOT EXISTS `order_status_history` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `order_id` VARCHAR(32) NOT NULL,
  `status` VARCHAR(40) NOT NULL,
  `actor_id` VARCHAR(32) NULL,
  `actor_label` VARCHAR(120) NOT NULL,
  `note` VARCHAR(255) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_osh_order_created` (`order_id`, `created_at`),
  CONSTRAINT `fk_osh_order` FOREIGN KEY (`order_id`) REFERENCES `orders` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 14. Payments ledger
CREATE TABLE IF NOT EXISTS `payments` (
  `id` VARCHAR(32) NOT NULL,
  `order_id` VARCHAR(32) NOT NULL,
  `method` ENUM('Razorpay','COD') NOT NULL,
  `gateway_order_id` VARCHAR(64) NULL,
  `gateway_payment_id` VARCHAR(64) NULL,
  `amount` DECIMAL(10,2) NOT NULL,
  `status` VARCHAR(48) NOT NULL,
  `webhook_verified` VARCHAR(32) NOT NULL DEFAULT 'Pending',
  `cod_verified` TINYINT(1) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_payments_order` (`order_id`),
  KEY `idx_payments_gateway_order` (`gateway_order_id`),
  CONSTRAINT `fk_payments_order` FOREIGN KEY (`order_id`) REFERENCES `orders` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 15. Razorpay webhook events (unique event_id for deduplication)
CREATE TABLE IF NOT EXISTS `webhook_events` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `event_id` VARCHAR(64) NOT NULL,
  `event_type` VARCHAR(64) NOT NULL,
  `order_id` VARCHAR(32) NULL,
  `signature_valid` TINYINT(1) NOT NULL DEFAULT 0,
  `outcome` VARCHAR(64) NOT NULL,
  `payload_json` JSON NOT NULL,
  `received_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_webhook_event_id` (`event_id`),
  KEY `idx_webhook_order` (`order_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 16. Refunds ledger (unique idempotency_key prevents duplicate refunds)
CREATE TABLE IF NOT EXISTS `refunds` (
  `id` VARCHAR(32) NOT NULL,
  `order_id` VARCHAR(32) NOT NULL,
  `payment_id` VARCHAR(32) NULL,
  `customer_name` VARCHAR(120) NOT NULL,
  `amount` DECIMAL(10,2) NOT NULL,
  `refund_type` ENUM('Full','Partial') NOT NULL,
  `reason` VARCHAR(255) NOT NULL,
  `idempotency_key` VARCHAR(96) NOT NULL,
  `razorpay_refund_id` VARCHAR(64) NULL,
  `status` ENUM('Pending','Processing','Completed','Failed') NOT NULL DEFAULT 'Pending',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_refunds_idempotency` (`idempotency_key`),
  KEY `idx_refunds_order` (`order_id`),
  CONSTRAINT `fk_refunds_order` FOREIGN KEY (`order_id`) REFERENCES `orders` (`id`),
  CONSTRAINT `fk_refunds_payment` FOREIGN KEY (`payment_id`) REFERENCES `payments` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 17. Live GPS breadcrumb pings
CREATE TABLE IF NOT EXISTS `gps_locations` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `partner_id` VARCHAR(32) NOT NULL,
  `order_id` VARCHAR(32) NULL,
  `lat` DECIMAL(9,6) NOT NULL,
  `lng` DECIMAL(9,6) NOT NULL,
  `speed_kmph` DECIMAL(5,1) NOT NULL DEFAULT 0.0,
  `accuracy_m` DECIMAL(5,1) NOT NULL DEFAULT 8.0,
  `heading_deg` DECIMAL(5,1) NOT NULL DEFAULT 0.0,
  `battery_pct` INT NOT NULL DEFAULT 100,
  `signal_label` VARCHAR(32) NOT NULL DEFAULT '4G Strong',
  `recorded_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_gps_partner_recorded` (`partner_id`, `recorded_at`),
  KEY `idx_gps_order_recorded` (`order_id`, `recorded_at`),
  CONSTRAINT `fk_gps_partner` FOREIGN KEY (`partner_id`) REFERENCES `users` (`id`),
  CONSTRAINT `fk_gps_order` FOREIGN KEY (`order_id`) REFERENCES `orders` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 18. Delivery partner shift & GPS broadcast logs
CREATE TABLE IF NOT EXISTS `partner_shift_logs` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `partner_id` VARCHAR(32) NOT NULL,
  `event_text` VARCHAR(160) NOT NULL,
  `is_available` TINYINT(1) NOT NULL DEFAULT 0,
  `gps_broadcast_active` TINYINT(1) NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_shift_partner_created` (`partner_id`, `created_at`),
  CONSTRAINT `fk_shift_partner` FOREIGN KEY (`partner_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 19. Delivery issue reports (partner escalates instead of cancelling)
CREATE TABLE IF NOT EXISTS `delivery_issues` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `order_id` VARCHAR(32) NOT NULL,
  `partner_id` VARCHAR(32) NOT NULL,
  `issue_type` VARCHAR(80) NOT NULL,
  `details` TEXT NOT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_issues_order` (`order_id`),
  KEY `idx_issues_partner` (`partner_id`),
  CONSTRAINT `fk_issues_order` FOREIGN KEY (`order_id`) REFERENCES `orders` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_issues_partner` FOREIGN KEY (`partner_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 20. In-app & FCM push notification log
CREATE TABLE IF NOT EXISTS `notifications` (
  `id` VARCHAR(32) NOT NULL,
  `user_id` VARCHAR(32) NULL,
  `target_role` VARCHAR(32) NULL,
  `order_id` VARCHAR(32) NULL,
  `title` VARCHAR(140) NOT NULL,
  `body` TEXT NOT NULL,
  `is_read` TINYINT(1) NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_notif_user_read` (`user_id`, `is_read`, `created_at`),
  KEY `idx_notif_role_read` (`target_role`, `is_read`, `created_at`),
  CONSTRAINT `fk_notif_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 21. Immutable admin audit logs
CREATE TABLE IF NOT EXISTS `audit_logs` (
  `id` VARCHAR(32) NOT NULL,
  `actor_name` VARCHAR(120) NOT NULL,
  `actor_role` VARCHAR(32) NOT NULL,
  `action` VARCHAR(64) NOT NULL,
  `entity` VARCHAR(120) NOT NULL,
  `old_value` VARCHAR(255) NULL,
  `new_value` VARCHAR(255) NULL,
  `channel` VARCHAR(48) NOT NULL DEFAULT 'API',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_audit_action_created` (`action`, `created_at`),
  KEY `idx_audit_entity` (`entity`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
