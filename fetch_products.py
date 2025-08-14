import mysql.connector
from mysql.connector import Error
import pandas as pd
import re
import json
import sys
 
# MySQL config
CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'Dev@ved0511',
    'database': 'overstockart_opencart',
    'port': 3306
}
 
# Settings
target_email = sys.argv[1]
limit1 = 2  # Bestseller
limit2 = 3  # Top products in city
limit3 = 1  # Price range best
top_n=10
 
def get_most_used_city(email):
    query = """
        SELECT shipping_city, COUNT(*) AS address_usage_count
        FROM ⁠ order ⁠
        WHERE email = %s
          AND order_status_id NOT IN (0,7,8,9,10,12,13,14,16,17,19,20,27,30)
        GROUP BY shipping_city
        ORDER BY address_usage_count DESC
        LIMIT 1;
    """
    try:
        conn = mysql.connector.connect(**CONFIG)
        cursor = conn.cursor()
        cursor.execute(query, (email,))
        result = cursor.fetchone()
        return result[0] if result else None
    except Error as e:
        print("Error fetching city:", e)
    finally:
        if conn.is_connected():
            cursor.close()
            conn.close()
    return None
 
def get_preferred_price_range(email):
    query = """
        SELECT price_range, COUNT(*) AS product_count
        FROM (
            SELECT CONCAT(
                FLOOR(p.price / 50) * 50, '-', (FLOOR(p.price / 50) * 50) + 50
            ) AS price_range
            FROM ⁠ order ⁠ o
            JOIN order_product op ON o.order_id = op.order_id
            JOIN product p ON op.product_id = p.product_id
            WHERE o.email = %s
              AND o.order_status_id NOT IN (0,7,8,9,10,12,13,14,16,17,19,20,27,30)
        ) AS derived_table
        GROUP BY price_range
        ORDER BY product_count DESC
        LIMIT 1;
    """
    try:
        conn = mysql.connector.connect(**CONFIG)
        cursor = conn.cursor()
        cursor.execute(query, (email,))
        result = cursor.fetchone()
        if result:
            match = re.match(r'(\d+)-(\d+)', result[0])
            if match:
                return int(match.group(1)), int(match.group(2))
    except Error as e:
        print("Error fetching price range:", e)
    finally:
        if conn.is_connected():
            cursor.close()
            conn.close()
    return None, None
 
def get_top_category_matches(email, top_n):
    try:
        conn = mysql.connector.connect(**CONFIG)
        cursor = conn.cursor()
 
        # Step 1: Get last ordered product
        cursor.execute("""
            SELECT op.product_id
            FROM ⁠ order ⁠ o
            JOIN order_product op ON o.order_id = op.order_id
            WHERE o.email = %s
              AND o.order_status_id NOT IN (0,7,8,9,10,12,13,14,16,17,19,20,27,30)
            ORDER BY o.date_added DESC
            LIMIT 1;
        """, (email,))
        row = cursor.fetchone()
        if not row:
            return []
 
        last_product_id = row[0]
 
        # Step 2: Get all product-category mappings
        cursor.execute("SELECT product_id, category_id FROM product_category_map")
        df = pd.DataFrame(cursor.fetchall(), columns=['product_id', 'category_id'])
 
        product_to_cats = df.groupby('product_id')['category_id'].apply(set).to_dict()
        base_cats = product_to_cats.get(last_product_id, set())
 
        results = []
        for pid, cats in product_to_cats.items():
            if pid == last_product_id:
                continue
            match_pct = 100 * len(base_cats & cats) / len(base_cats) if base_cats else 0.0
            results.append((pid, round(match_pct, 2)))
 
        top_matches = sorted(results, key=lambda x: x[1], reverse=True)[:top_n]
        return top_matches
 
    except Exception as e:
        print("Error in get_top_category_matches:", e)
        return []
    finally:
        if conn.is_connected():
            cursor.close()
            conn.close()
 
def run_main_query(city, min_price, max_price):
    QUERY = f"""
    (
        SELECT
            op.product_id AS label,
            COUNT(*) AS metric
        FROM ⁠ order ⁠ o
        JOIN order_product op ON o.order_id = op.order_id
        WHERE o.date_added >= (
            SELECT DATE_SUB(MAX(date_added), INTERVAL 30 DAY)
            FROM ⁠ order ⁠
            WHERE order_status_id NOT IN (0,7,8,9,10,12,13,14,16,17,19,20,27,30)
        )
        AND o.order_status_id NOT IN (0,7,8,9,10,12,13,14,16,17,19,20,27,30)
        GROUP BY op.product_id
        ORDER BY metric DESC
        LIMIT {limit1}
    )
    UNION ALL
    (
        SELECT
            op.product_id AS label,
            SUM(op.quantity) AS metric
        FROM ⁠ order ⁠ o
        JOIN order_product op ON o.order_id = op.order_id
        WHERE o.shipping_city = %s
          AND o.date_added >= (
              SELECT DATE_SUB(MAX(date_added), INTERVAL 2 YEAR)
              FROM ⁠ order ⁠
              WHERE order_status_id NOT IN (0,7,8,9,10,12,13,14,16,17,19,20,27,30)
          )
          AND o.order_status_id NOT IN (0,7,8,9,10,12,13,14,16,17,19,20,27,30)
        GROUP BY op.product_id
        ORDER BY metric DESC
        LIMIT {limit2}
    )
    UNION ALL
    (
        SELECT
            op.product_id AS label,
            COUNT(*) AS metric
        FROM ⁠ order ⁠ o
        INNER JOIN order_product op ON o.order_id = op.order_id
        INNER JOIN product p ON op.product_id = p.product_id
        WHERE o.order_status_id NOT IN (0,7,8,9,10,12,13,14,16,17,19,20,27,30)
          AND p.price BETWEEN %s AND %s
        GROUP BY p.product_id, op.name, p.price, p.model
        ORDER BY metric DESC
        LIMIT {limit3}
    );
    """
    try:
        conn = mysql.connector.connect(**CONFIG)
        cursor = conn.cursor()
        cursor.execute(QUERY, (city, min_price, max_price))
        results = cursor.fetchall()
        return [row[0] for row in results]
    except Error as e:
        print("Error running main query:", e)
        return []
    finally:
        if conn.is_connected():
            cursor.close()
            conn.close()
 
# ===============================
# MAIN PROGRAM
# ===============================
if _name_ == "_main_":
    detected_city = get_most_used_city(target_email)
    min_price, max_price = get_preferred_price_range(target_email)
 
    top_category_matches = get_top_category_matches(target_email, top_n)
    category_product_ids = [pid for pid, match_pct in top_category_matches]
 
    product_ids = category_product_ids
    if detected_city and min_price is not None:
        main_query_product_ids = run_main_query(detected_city, min_price, max_price)
        product_ids.extend(main_query_product_ids)
 
    # Remove duplicates and output as JSON
    unique_product_ids = list(set(product_ids))
    print(json.dumps({"product_ids": unique_product_ids}))
 
serialize:
 
import mysql.connector

import phpserialize

from mysql.connector import Error
 
CONFIG = {

    'host': 'localhost',

    'port': 3306,

    'user': 'root',

    'password': 'Dev@ved0511',

    'database': 'overstockart_opencart'

}
 
def extract_categories_from_serialized():

    try:

        conn = mysql.connector.connect(**CONFIG)

        cursor = conn.cursor()

        cursor.execute("""

            CREATE TABLE IF NOT EXISTS product_category_map (

                product_id INT NOT NULL,

                category_id INT NOT NULL,

                PRIMARY KEY (product_id, category_id)

            )

        """)

        cursor.execute("SELECT product_id, categories FROM product")

        rows = cursor.fetchall()

        insert_query = "INSERT IGNORE INTO product_category_map (product_id, category_id) VALUES (%s, %s)"

        for product_id, serialized in rows:

            try:

                if not serialized or serialized.strip() == "" or serialized == "a:0:{}":

                    continue

                parsed = phpserialize.loads(serialized.encode(), decode_strings=True)

                category_ids = []

                for value in parsed.values():

                    if str(value).strip().isdigit():

                        category_ids.append(int(value))

                data_to_insert = [(product_id, cat_id) for cat_id in category_ids]

                if data_to_insert:

                    cursor.executemany(insert_query, data_to_insert)

            except Exception as e:

                print(f"[❌ Error] Product ID {product_id}: {e}")

        conn.commit()

        print("✅ Category mapping completed successfully.")

    except Error as e:

        print("❌ MySQL Error:", e)

    finally:

        if conn.is_connected():

            cursor.close()

            conn.close()

            print("MySQL connection closed.")