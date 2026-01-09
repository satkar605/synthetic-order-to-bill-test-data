"""
Data validation using Pandera schemas.
"""
import pandas as pd
import pandera as pa
from pathlib import Path
from typing import Dict


# Define schemas for each table
customer_schema = pa.DataFrameSchema({
    "customer_id": pa.Column(str, pa.Check.str_startswith("CUST_")),
    "legal_name": pa.Column(str, pa.Check.str_length(min_value=1)),
    "tax_id": pa.Column(str, nullable=True),
    "segment": pa.Column(str, pa.Check.isin(["enterprise", "mid_market", "smb"])),
    "state": pa.Column(str, pa.Check.str_length(equal_to=2)),
    "created_at": pa.Column(pd.Timestamp)
})

contract_schema = pa.DataFrameSchema({
    "contract_id": pa.Column(str, pa.Check.str_startswith("CNT_")),
    "customer_id": pa.Column(str, pa.Check.str_startswith("CUST_")),
    "start_date": pa.Column(pd.Timestamp),
    "end_date": pa.Column(pd.Timestamp, nullable=True),
    "plan_id": pa.Column(str),
    "status": pa.Column(str, pa.Check.isin(["active", "suspended", "terminated", "pending"])),
    "terms": pa.Column(str)
})

order_schema = pa.DataFrameSchema({
    "order_id": pa.Column(str, pa.Check.str_startswith("ORD_")),
    "customer_id": pa.Column(str, pa.Check.str_startswith("CUST_")),
    "channel": pa.Column(str, pa.Check.isin(["web", "affiliate", "internal"])),
    "created_at": pa.Column(pd.Timestamp),
    "status": pa.Column(str, pa.Check.isin(["pending", "submitted", "completed", "cancelled"])),
    "contract_id": pa.Column(str, nullable=True)
})

order_item_schema = pa.DataFrameSchema({
    "order_item_id": pa.Column(str, pa.Check.str_startswith("OI_")),
    "order_id": pa.Column(str, pa.Check.str_startswith("ORD_")),
    "sku": pa.Column(str),
    "quantity": pa.Column(int, pa.Check.greater_than(0)),
    "unit_price": pa.Column(float, pa.Check.greater_than_or_equal_to(0)),
    "discount_pct": pa.Column(float, pa.Check.in_range(0, 1))
})

invoice_schema = pa.DataFrameSchema({
    "invoice_id": pa.Column(str, pa.Check.str_startswith("INV_")),
    "customer_id": pa.Column(str, pa.Check.str_startswith("CUST_")),
    "period_start": pa.Column(pd.Timestamp),
    "period_end": pa.Column(pd.Timestamp),
    "subtotal": pa.Column(float, pa.Check.greater_than_or_equal_to(0)),
    "tax": pa.Column(float, pa.Check.greater_than_or_equal_to(0)),
    "total": pa.Column(float, pa.Check.greater_than_or_equal_to(0)),
    "status": pa.Column(str, pa.Check.isin(["draft", "issued", "paid", "overdue", "cancelled"]))
})

payment_schema = pa.DataFrameSchema({
    "payment_id": pa.Column(str, pa.Check.str_startswith("PAY_")),
    "invoice_id": pa.Column(str, pa.Check.str_startswith("INV_")),
    "paid_at": pa.Column(pd.Timestamp),
    "amount": pa.Column(float, pa.Check.greater_than(0)),
    "method": pa.Column(str, pa.Check.isin(["credit_card", "ach", "wire", "check"])),
    "status": pa.Column(str, pa.Check.isin(["pending", "completed", "failed", "refunded"])),
    "failure_reason": pa.Column(str, nullable=True)
})

ticket_schema = pa.DataFrameSchema({
    "ticket_id": pa.Column(str, pa.Check.str_startswith("TKT_")),
    "customer_id": pa.Column(str, pa.Check.str_startswith("CUST_")),
    "created_at": pa.Column(pd.Timestamp),
    "category": pa.Column(str, pa.Check.isin(["billing", "provisioning", "technical", "account"])),
    "severity": pa.Column(str, pa.Check.isin(["low", "medium", "high", "critical"])),
    "linked_order_id": pa.Column(str, nullable=True),
    "linked_invoice_id": pa.Column(str, nullable=True),
    "status": pa.Column(str, pa.Check.isin(["open", "in_progress", "resolved", "closed"])),
    "resolved_at": pa.Column(pd.Timestamp, nullable=True),
    "resolution_code": pa.Column(str, nullable=True)
})


SCHEMAS = {
    'customers': customer_schema,
    'contracts': contract_schema,
    'orders': order_schema,
    'order_items': order_item_schema,
    'invoices': invoice_schema,
    'payments': payment_schema,
    'tickets': ticket_schema
}


def validate_table(table_name: str, df: pd.DataFrame) -> Dict[str, any]:
    """Validate a single table against its schema."""
    schema = SCHEMAS.get(table_name)
    if not schema:
        return {'valid': False, 'error': f'No schema defined for {table_name}'}
    
    try:
        schema.validate(df, lazy=True)
        return {'valid': True, 'table': table_name, 'rows': len(df)}
    except pa.errors.SchemaErrors as e:
        return {
            'valid': False,
            'table': table_name,
            'rows': len(df),
            'errors': e.failure_cases.to_dict('records')
        }


def validate_all_tables(data_dir: str = "data_factory/outputs") -> pd.DataFrame:
    """Validate all tables in the output directory."""
    data_path = Path(data_dir)
    results = []
    
    for table_name, schema in SCHEMAS.items():
        parquet_path = data_path / f"{table_name}.parquet"
        csv_path = data_path / f"{table_name}.csv"
        
        if parquet_path.exists():
            df = pd.read_parquet(parquet_path)
        elif csv_path.exists():
            df = pd.read_csv(csv_path)
        else:
            results.append({
                'table': table_name,
                'valid': False,
                'error': 'File not found'
            })
            continue
        
        result = validate_table(table_name, df)
        results.append(result)
    
    return pd.DataFrame(results)


if __name__ == "__main__":
    results = validate_all_tables()
    print("\nValidation Results:")
    print(results.to_string(index=False))

