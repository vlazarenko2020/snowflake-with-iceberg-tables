-- 1. Check that the target stage exists and see its settings
--    (S3 URL, storage integration, default file format)
DESC STAGE EXTARNAL_TABLES_DB.BRONZE.S3_BRONZE_EXTERNAL_TABLES_STAGE;




-- 2. Check whether the daily_sale/ folder already has files, so nothing gets overwritten                         7
--    (it was empty)
LIST @EXTARNAL_TABLES_DB.BRONZE.S3_BRONZE_EXTERNAL_TABLES_STAGE/daily_sale/;




-- 3. Generate 5,000 synthetic rows and unload them directly to the stage as one Parquet file
--    (no table is created; the data exists only in the file)
COPY INTO @EXTARNAL_TABLES_DB.BRONZE.S3_BRONZE_EXTERNAL_TABLES_STAGE/daily_sale/daily_sale.parquet
FROM (
  SELECT
    SEQ4() + 1                                                         AS SALE_ID,        -- sequential ID 1..50070
    DATEADD(day, -UNIFORM(0, 364, RANDOM()), '2026-12-08'::DATE)       AS SALE_DATE,      -- random date in the last year
    'STORE_' || LPAD(UNIFORM(1, 50, RANDOM()), 3, '0')                 AS STORE_ID,       -- 50 stores
    DECODE(UNIFORM(1, 5, RANDOM()), 1,'North',2,'South',3,'East',4,'West','Central') AS REGION,
    'PROD_' || LPAD(UNIFORM(1, 200, RANDOM()), 4, '0')                 AS PRODUCT_ID,     -- 200 products
    DECODE(UNIFORM(1, 6, RANDOM()), 1,'Electronics',2,'Clothing',3,'Grocery',4,'Home',5,'Toys','Sports') AS CATEGORY,
    'CUST_' || LPAD(UNIFORM(1, 2000, RANDOM()), 5, '0')                AS CUSTOMER_ID,    -- 2,000 customers
    UNIFORM(1, 20, RANDOM())                                           AS QUANTITY,       -- 1..20 units
    ROUND(UNIFORM(1::FLOAT, 500::FLOAT, RANDOM()), 2)::NUMBER(10,2)    AS UNIT_PRICE,     -- $1..$500
    ROUND(UNIFORM(0::FLOAT, 0.3::FLOAT, RANDOM()), 2)::NUMBER(4,2)     AS DISCOUNT_PCT,   -- 0..30% discount
    ROUND(QUANTITY * UNIT_PRICE * (1 - DISCOUNT_PCT), 2)::NUMBER(12,2) AS TOTAL_AMOUNT,   -- calculated from the columns above
    DECODE(UNIFORM(1, 4, RANDOM()), 1,'Cash',2,'Credit Card',3,'Debit Card','Mobile') AS PAYMENT_METHOD,
    CURRENT_TIMESTAMP()::TIMESTAMP_NTZ                                 AS CREATED_AT      -- time the data was generated
  FROM TABLE(GENERATOR(ROWCOUNT => 5000))     -- produces 5,000 rows
)
FILE_FORMAT = (TYPE = PARQUET)   -- write Parquet instead of the stage's default CSV
HEADER = TRUE                    -- keep the real column names in the Parquet file
SINGLE = TRUE                    -- write one file instead of several parts
MAX_FILE_SIZE = 268435456;       -- 256 MB size limit, so SINGLE doesn't fail on the 16 MB default





-- 4. Create a named Parquet file format; staged files can't be queried with an inline format
CREATE FILE FORMAT IF NOT EXISTS EXTARNAL_TABLES_DB.BRONZE.PARQUET_FF TYPE = PARQUET;





-- 5. Read the file back to check it: row count, date range, total sales
SELECT COUNT(*)                              AS ROWS_IN_FILE,   -- 5000
       MIN($1:SALE_DATE::DATE)               AS MIN_DATE,       -- 2025-12-09
       MAX($1:SALE_DATE::DATE)               AS MAX_DATE,       -- 2026-12-08
       SUM($1:TOTAL_AMOUNT::NUMBER(12,2))    AS TOTAL_SALES     -- 10,904,990.55
FROM @EXTARNAL_TABLES_DB.BRONZE.S3_BRONZE_EXTERNAL_TABLES_STAGE/daily_sale/
     (FILE_FORMAT => 'EXTARNAL_TABLES_DB.BRONZE.PARQUET_FF');


