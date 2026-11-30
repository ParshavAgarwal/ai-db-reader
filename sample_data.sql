-- Practice database. Run this in MySQL Workbench / MySQL shell.
CREATE DATABASE IF NOT EXISTS shop_demo;
USE shop_demo;

CREATE TABLE customers (
  id INT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(50),
  city VARCHAR(50)
);

CREATE TABLE orders (
  id INT PRIMARY KEY AUTO_INCREMENT,
  customer_id INT,
  product VARCHAR(50),
  amount DECIMAL(10,2),
  order_date DATE,
  FOREIGN KEY (customer_id) REFERENCES customers(id)
);

INSERT INTO customers (name, city) VALUES
 ('Aman','Delhi'),('Riya','Mumbai'),('Karan','Delhi'),
 ('Sneha','Pune'),('Vikram','Mumbai');

INSERT INTO orders (customer_id, product, amount, order_date) VALUES
 (1,'Laptop',55000,'2026-09-12'),(1,'Mouse',700,'2026-10-02'),
 (2,'Phone',30000,'2026-10-15'),(3,'Keyboard',1500,'2026-10-20'),
 (4,'Laptop',60000,'2026-11-01'),(5,'Phone',28000,'2026-11-10'),
 (2,'Headphones',3500,'2026-11-18'),(3,'Laptop',52000,'2026-11-20');

-- SAFETY: create a read-only user for the app (recommended!)
CREATE USER IF NOT EXISTS 'ai_reader'@'localhost' IDENTIFIED BY 'readonly123';
GRANT SELECT ON shop_demo.* TO 'ai_reader'@'localhost';
FLUSH PRIVILEGES;
