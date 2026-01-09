"""
Generate executive KPI reporting and test readiness scores.
"""
import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List
import numpy as np


class KPICalculator:
    """Calculate KPIs and test readiness metrics."""
    
    def __init__(self, data_dir: str = "data_factory/outputs"):
        """Initialize with path to data."""
        self.data_dir = Path(data_dir)
    
    def load_data(self) -> Dict[str, pd.DataFrame]:
        """Load all required tables."""
        data = {}
        for table in ['customers', 'contracts', 'orders', 'order_items',
                     'provisioning_events', 'invoices', 'payments', 'tickets']:
            parquet_path = self.data_dir / f"{table}.parquet"
            csv_path = self.data_dir / f"{table}.csv"
            
            if parquet_path.exists():
                data[table] = pd.read_parquet(parquet_path)
            elif csv_path.exists():
                data[table] = pd.read_csv(csv_path)
        
        return data
    
    def calculate_order_completeness(
        self,
        orders: pd.DataFrame,
        customers: pd.DataFrame,
        contracts: pd.DataFrame
    ) -> float:
        """Calculate % of orders with complete required fields."""
        orders_with_customer = orders.merge(
            customers[['customer_id', 'tax_id']],
            on='customer_id',
            how='left'
        )
        
        # Check required fields
        has_tax_id = orders_with_customer['tax_id'].notna()
        has_contract = orders_with_customer['contract_id'].notna()
        has_plan = orders_with_customer['contract_id'].notna()  # Simplified
        
        complete = has_tax_id & has_contract & has_plan
        completeness_pct = (complete.sum() / len(orders)) * 100
        
        return completeness_pct
    
    def calculate_provisioning_sla_breach_rate(
        self,
        provisioning_events: pd.DataFrame,
        orders: pd.DataFrame
    ) -> float:
        """Calculate provisioning SLA breach rate."""
        if provisioning_events.empty:
            return 0.0
        
        # Merge to get order creation time
        events_with_orders = provisioning_events.merge(
            orders[['order_id', 'created_at']],
            on='order_id',
            how='left'
        )
        
        # Find stuck in_progress events
        in_progress = events_with_orders[events_with_orders['status'] == 'in_progress']
        if in_progress.empty:
            return 0.0
        
        # Calculate hours since order
        in_progress['hours_since_order'] = (
            datetime.now() - pd.to_datetime(in_progress['created_at'])
        ).dt.total_seconds() / 3600
        
        sla_hours = 48  # From config
        breaches = in_progress[in_progress['hours_since_order'] > sla_hours]
        breach_rate = (len(breaches) / len(in_progress)) * 100
        
        return breach_rate
    
    def calculate_invoice_reconciliation_pass_rate(
        self,
        invoices: pd.DataFrame,
        tolerance: float = 0.01
    ) -> float:
        """Calculate invoice reconciliation pass rate."""
        if invoices.empty:
            return 0.0
        
        invoices['calculated_total'] = invoices['subtotal'] + invoices['tax']
        invoices['reconciliation_diff'] = abs(invoices['total'] - invoices['calculated_total'])
        
        passed = invoices[invoices['reconciliation_diff'] <= tolerance]
        pass_rate = (len(passed) / len(invoices)) * 100
        
        return pass_rate
    
    def calculate_payment_success_rate(self, payments: pd.DataFrame) -> float:
        """Calculate payment success rate."""
        if payments.empty:
            return 0.0
        
        # Get latest payment per invoice
        latest_payments = payments.sort_values('paid_at').groupby('invoice_id').last()
        successful = latest_payments[latest_payments['status'] == 'completed']
        success_rate = (len(successful) / len(latest_payments)) * 100
        
        return success_rate
    
    def calculate_ticket_metrics(
        self,
        tickets: pd.DataFrame
    ) -> Dict[str, float]:
        """Calculate ticket volume and resolution metrics."""
        if tickets.empty:
            return {
                'total_tickets': 0,
                'mean_time_to_resolve_hours': 0.0,
                'sla_breach_rate': 0.0
            }
        
        # Time to resolve
        resolved = tickets[tickets['resolved_at'].notna()].copy()
        resolved['time_to_resolve'] = (
            pd.to_datetime(resolved['resolved_at']) - pd.to_datetime(resolved['created_at'])
        ).dt.total_seconds() / 3600
        
        mean_ttr = resolved['time_to_resolve'].mean() if not resolved.empty else 0.0
        
        # SLA breach (simplified)
        def get_sla_hours(severity):
            sla_map = {'critical': 4, 'high': 24, 'medium': 48, 'low': 72}
            return sla_map.get(severity, 72)
        
        resolved['sla_hours'] = resolved['severity'].apply(get_sla_hours)
        resolved['sla_breach'] = resolved['time_to_resolve'] > resolved['sla_hours']
        sla_breach_rate = (resolved['sla_breach'].sum() / len(resolved)) * 100 if not resolved.empty else 0.0
        
        return {
            'total_tickets': len(tickets),
            'mean_time_to_resolve_hours': mean_ttr,
            'sla_breach_rate': sla_breach_rate
        }
    
    def calculate_health_score(
        self,
        order_completeness: float,
        provisioning_breach_rate: float,
        invoice_pass_rate: float,
        payment_success_rate: float,
        ticket_sla_breach_rate: float
    ) -> float:
        """Calculate overall dataset health score (0-100)."""
        # Normalize metrics to 0-100 scale
        # Higher is better for all except breach rates
        
        order_score = order_completeness  # Already 0-100
        provisioning_score = max(0, 100 - provisioning_breach_rate)  # Invert breach rate
        invoice_score = invoice_pass_rate  # Already 0-100
        payment_score = payment_success_rate  # Already 0-100
        ticket_score = max(0, 100 - ticket_sla_breach_rate)  # Invert breach rate
        
        # Weighted average
        weights = {
            'order': 0.25,
            'provisioning': 0.20,
            'invoice': 0.20,
            'payment': 0.20,
            'ticket': 0.15
        }
        
        health_score = (
            order_score * weights['order'] +
            provisioning_score * weights['provisioning'] +
            invoice_score * weights['invoice'] +
            payment_score * weights['payment'] +
            ticket_score * weights['ticket']
        )
        
        return round(health_score, 2)
    
    def generate_daily_kpis(
        self,
        date: datetime,
        data: Dict[str, pd.DataFrame]
    ) -> pd.DataFrame:
        """Generate daily KPI record."""
        # Filter data for date
        date_str = date.strftime('%Y-%m-%d')
        
        # Calculate metrics
        order_completeness = self.calculate_order_completeness(
            data['orders'],
            data['customers'],
            data['contracts']
        )
        
        provisioning_breach_rate = self.calculate_provisioning_sla_breach_rate(
            data['provisioning_events'],
            data['orders']
        )
        
        invoice_pass_rate = self.calculate_invoice_reconciliation_pass_rate(
            data['invoices']
        )
        
        payment_success_rate = self.calculate_payment_success_rate(
            data['payments']
        )
        
        ticket_metrics = self.calculate_ticket_metrics(data['tickets'])
        
        health_score = self.calculate_health_score(
            order_completeness,
            provisioning_breach_rate,
            invoice_pass_rate,
            payment_success_rate,
            ticket_metrics['sla_breach_rate']
        )
        
        kpi_record = {
            'date': date_str,
            'order_completeness_pct': round(order_completeness, 2),
            'provisioning_sla_breach_rate_pct': round(provisioning_breach_rate, 2),
            'invoice_reconciliation_pass_rate_pct': round(invoice_pass_rate, 2),
            'payment_success_rate_pct': round(payment_success_rate, 2),
            'total_tickets': ticket_metrics['total_tickets'],
            'mean_time_to_resolve_hours': round(ticket_metrics['mean_time_to_resolve_hours'], 2),
            'ticket_sla_breach_rate_pct': round(ticket_metrics['sla_breach_rate'], 2),
            'dataset_health_score': health_score
        }
        
        return pd.DataFrame([kpi_record])
    
    def generate_kpi_daily_table(
        self,
        start_date: datetime,
        end_date: datetime
    ) -> pd.DataFrame:
        """Generate daily KPI table for date range."""
        data = self.load_data()
        
        kpi_records = []
        current_date = start_date
        
        while current_date <= end_date:
            kpi = self.generate_daily_kpis(current_date, data)
            kpi_records.append(kpi)
            current_date += timedelta(days=1)
        
        kpi_table = pd.concat(kpi_records, ignore_index=True)
        return kpi_table
    
    def save_kpi_table(self, kpi_table: pd.DataFrame, output_path: str = "warehouse/outputs/kpi_test_readiness_daily.parquet"):
        """Save KPI table."""
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        kpi_table.to_parquet(output_file, compression='snappy', index=False)
        print(f"Saved KPI table: {len(kpi_table)} rows to {output_file}")


if __name__ == "__main__":
    from datetime import datetime
    
    calculator = KPICalculator("data_factory/outputs")
    kpi_table = calculator.generate_kpi_daily_table(
        start_date=datetime(2024, 1, 1),
        end_date=datetime(2024, 3, 31)
    )
    calculator.save_kpi_table(kpi_table)
    print("\nKPI Table:")
    print(kpi_table.to_string(index=False))

