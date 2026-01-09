"""
Build star schema (dimensional model) from operational tables.
"""
import pandas as pd
from pathlib import Path
from datetime import datetime
from typing import Dict


class StarSchemaBuilder:
    """Builds BI-friendly star schema from operational data."""
    
    def __init__(self, data_dir: str = "data_factory/outputs"):
        """Initialize with path to operational data."""
        self.data_dir = Path(data_dir)
    
    def load_operational_data(self) -> Dict[str, pd.DataFrame]:
        """Load all operational tables."""
        import json
        tables = {}
        for table in ['customers', 'contracts', 'orders', 'order_items',
                     'provisioning_events', 'invoices', 'payments', 'tickets']:
            # Try parquet first, then csv
            parquet_path = self.data_dir / f"{table}.parquet"
            csv_path = self.data_dir / f"{table}.csv"
            
            if parquet_path.exists():
                tables[table] = pd.read_parquet(parquet_path)
            elif csv_path.exists():
                tables[table] = pd.read_csv(csv_path)
            else:
                print(f"Warning: {table} not found")
        
        # Load plans from seed data (not generated)
        seed_dir = self.data_dir.parent / 'seed'
        plans_path = seed_dir / 'plans.json'
        if plans_path.exists():
            with open(plans_path, 'r') as f:
                plans_data = json.load(f)
            tables['plans'] = pd.DataFrame(plans_data)
        else:
            print("Warning: plans.json not found in seed directory")
            tables['plans'] = pd.DataFrame()
        
        return tables
    
    def build_dim_customer(self, customers: pd.DataFrame) -> pd.DataFrame:
        """Build customer dimension table."""
        dim = customers.copy()
        dim['customer_key'] = range(1, len(dim) + 1)
        dim['customer_effective_date'] = dim['created_at']
        dim['customer_current_flag'] = True
        
        # Reorder columns
        cols = ['customer_key', 'customer_id', 'legal_name', 'tax_id',
                'segment', 'state', 'created_at', 'customer_effective_date',
                'customer_current_flag']
        return dim[cols]
    
    def build_dim_plan(self, plans: pd.DataFrame) -> pd.DataFrame:
        """Build plan dimension table."""
        dim = plans.copy()
        dim['plan_key'] = range(1, len(dim) + 1)
        
        cols = ['plan_key', 'plan_id', 'plan_name', 'monthly_mrc',
                'setup_fee', 'is_premier', 'is_ssp']
        return dim[cols]
    
    def build_dim_date(self, start_date: datetime, end_date: datetime) -> pd.DataFrame:
        """Build date dimension table."""
        dates = pd.date_range(start=start_date, end=end_date, freq='D')
        
        dim_date = pd.DataFrame({
            'date_key': range(1, len(dates) + 1),
            'date': dates,
            'year': dates.year,
            'quarter': dates.quarter,
            'month': dates.month,
            'month_name': dates.strftime('%B'),
            'day_of_month': dates.day,
            'day_of_week': dates.dayofweek,
            'day_name': dates.strftime('%A'),
            'is_weekend': dates.dayofweek.isin([5, 6]),
            'is_month_end': dates.is_month_end,
            'is_quarter_end': dates.is_quarter_end,
            'is_year_end': dates.is_year_end
        })
        
        return dim_date
    
    def build_fact_orders(
        self,
        orders: pd.DataFrame,
        order_items: pd.DataFrame,
        customers: pd.DataFrame,
        contracts: pd.DataFrame
    ) -> pd.DataFrame:
        """Build orders fact table."""
        # Aggregate order items
        order_totals = order_items.groupby('order_id').agg({
            'quantity': 'sum',
            'unit_price': lambda x: (x * order_items.loc[x.index, 'quantity']).sum(),
            'discount_pct': 'mean'
        }).reset_index()
        order_totals.columns = ['order_id', 'total_quantity', 'total_amount', 'avg_discount_pct']
        
        # Merge with orders
        fact = orders.merge(order_totals, on='order_id', how='left')
        
        # Add customer and contract keys (simplified - would use dim keys in real implementation)
        fact = fact.merge(
            customers[['customer_id']].reset_index().rename(columns={'index': 'customer_key'}),
            on='customer_id',
            how='left'
        )
        
        # Calculate metrics
        fact['order_amount'] = fact['total_amount'] * (1 - fact['avg_discount_pct'].fillna(0))
        fact['order_date'] = pd.to_datetime(fact['created_at']).dt.date
        
        # Select fact columns
        cols = ['order_id', 'customer_id', 'contract_id', 'channel', 'status',
                'order_date', 'total_quantity', 'order_amount', 'created_at']
        return fact[cols]
    
    def build_fact_billing(
        self,
        invoices: pd.DataFrame,
        payments: pd.DataFrame,
        customers: pd.DataFrame
    ) -> pd.DataFrame:
        """Build billing fact table."""
        # Aggregate payments per invoice
        payment_summary = payments.groupby('invoice_id').agg({
            'amount': 'sum',
            'status': lambda x: 'completed' if 'completed' in x.values else x.iloc[-1],
            'paid_at': 'max'
        }).reset_index()
        payment_summary.columns = ['invoice_id', 'total_paid', 'payment_status', 'last_payment_date']
        
        # Merge with invoices
        fact = invoices.merge(payment_summary, on='invoice_id', how='left')
        
        # Calculate metrics
        fact['amount_due'] = fact['total'] - fact['total_paid'].fillna(0)
        fact['is_overdue'] = (fact['status'] == 'overdue') | (fact['amount_due'] > 0)
        fact['days_to_pay'] = (
            pd.to_datetime(fact['last_payment_date']) - pd.to_datetime(fact['period_end'])
        ).dt.days
        
        # Select fact columns
        cols = ['invoice_id', 'customer_id', 'period_start', 'period_end',
                'subtotal', 'tax', 'total', 'total_paid', 'amount_due',
                'is_overdue', 'days_to_pay', 'status']
        return fact[cols]
    
    def build_fact_tickets(
        self,
        tickets: pd.DataFrame,
        customers: pd.DataFrame
    ) -> pd.DataFrame:
        """Build tickets fact table."""
        fact = tickets.copy()
        
        # Calculate time to resolution
        fact['resolved_at'] = pd.to_datetime(fact['resolved_at'])
        fact['created_at'] = pd.to_datetime(fact['created_at'])
        fact['time_to_resolve_hours'] = (
            fact['resolved_at'] - fact['created_at']
        ).dt.total_seconds() / 3600
        fact['time_to_resolve_hours'] = fact['time_to_resolve_hours'].fillna(0)
        
        # Calculate SLA compliance (simplified: 24h for high, 48h for medium, 72h for low)
        def get_sla_hours(severity):
            sla_map = {'critical': 4, 'high': 24, 'medium': 48, 'low': 72}
            return sla_map.get(severity, 72)
        
        fact['sla_hours'] = fact['severity'].apply(get_sla_hours)
        fact['sla_breach'] = fact['time_to_resolve_hours'] > fact['sla_hours']
        fact['is_resolved'] = fact['status'].isin(['resolved', 'closed'])
        
        # Select fact columns
        cols = ['ticket_id', 'customer_id', 'created_at', 'category', 'severity',
                'linked_order_id', 'linked_invoice_id', 'status', 'resolved_at',
                'time_to_resolve_hours', 'sla_hours', 'sla_breach', 'is_resolved',
                'resolution_code']
        return fact[cols]
    
    def build_all(self, start_date: datetime, end_date: datetime) -> Dict[str, pd.DataFrame]:
        """Build all star schema tables."""
        print("Loading operational data...")
        ops_data = self.load_operational_data()
        
        print("Building dimensions...")
        dimensions = {
            'dim_customer': self.build_dim_customer(ops_data['customers']),
            'dim_plan': self.build_dim_plan(ops_data.get('plans', pd.DataFrame())),
            'dim_date': self.build_dim_date(start_date, end_date)
        }
        
        print("Building facts...")
        facts = {
            'fact_orders': self.build_fact_orders(
                ops_data['orders'],
                ops_data['order_items'],
                ops_data['customers'],
                ops_data['contracts']
            ),
            'fact_billing': self.build_fact_billing(
                ops_data['invoices'],
                ops_data['payments'],
                ops_data['customers']
            ),
            'fact_tickets': self.build_fact_tickets(
                ops_data['tickets'],
                ops_data['customers']
            )
        }
        
        return {**dimensions, **facts}
    
    def save_star_schema(self, star_schema: Dict[str, pd.DataFrame], output_dir: str = "warehouse/outputs"):
        """Save star schema tables."""
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        for table_name, df in star_schema.items():
            output_file = output_path / f"{table_name}.parquet"
            df.to_parquet(output_file, compression='snappy', index=False)
            print(f"Saved {table_name}: {len(df)} rows to {output_file}")


if __name__ == "__main__":
    from datetime import datetime
    
    builder = StarSchemaBuilder("data_factory/outputs")
    star_schema = builder.build_all(
        start_date=datetime(2024, 1, 1),
        end_date=datetime(2024, 3, 31)
    )
    builder.save_star_schema(star_schema, "warehouse/outputs")

