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