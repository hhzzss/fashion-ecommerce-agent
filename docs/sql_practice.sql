-- MySQL 8 学习查询。在 python manage.py init-db 后执行；这里没有删表/改数据。
SHOW TABLES;
DESCRIBE products;
DESCRIBE orders;

-- 1. 主键查询：金额分转元，保留两位小数。
SELECT product_id, name, material, ROUND(price_cents / 100.0, 2) AS price_yuan
FROM products WHERE product_id = 'P1001';

-- 2. 订单关联商品。实际 Python API 通过绑定参数查询，不能拼接用户文本。
SELECT o.order_id, o.status, o.purchased_at, o.delivered_at,
       p.product_id, p.name, p.material, p.customized
FROM orders AS o
JOIN products AS p ON o.product_id = p.product_id
WHERE o.order_id = 'A1001';

-- 3. 从签收时间计算天数，不能用 purchased_at 替代。
-- CURDATE() 使用数据库会话时区；先设置为上海的 +08:00。
SET time_zone = '+08:00';
SELECT order_id, delivered_at, DATEDIFF(CURDATE(), delivered_at) AS days_since_delivery
FROM orders WHERE status = 'delivered';

-- 4. GROUP BY 聚合：当前样例全部都是已支付订单；退款与取消需在真实业务另建口径。
SELECT p.product_id, p.name, COUNT(o.order_id) AS order_count,
       SUM(o.quantity) AS items_sold, ROUND(SUM(o.paid_cents) / 100.0, 2) AS sales_yuan
FROM products AS p
JOIN orders AS o ON o.product_id = p.product_id
GROUP BY p.product_id, p.name
ORDER BY sales_yuan DESC;

-- 5. LEFT JOIN：未来没有订单的商品也应显示，聚合 NULL 转 0。
SELECT p.product_id, p.name, COUNT(o.order_id) AS order_count,
       COALESCE(SUM(o.paid_cents), 0) AS sales_cents
FROM products AS p
LEFT JOIN orders AS o ON o.product_id = p.product_id
GROUP BY p.product_id, p.name;

-- 6. 查看 product_id 外键索引是否参与查询；本练习数据很小，优化器可能选择全表扫描。
EXPLAIN SELECT order_id FROM orders WHERE product_id = 'P1001';

-- 练习：按 status 分组统计订单数和支付金额；用 HAVING 筛选订单数大于 1 的商品。
