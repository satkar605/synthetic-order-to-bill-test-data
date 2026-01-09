"""
Main data generator for synthetic enterprise order-to-bill test data.
"""
import json
import uuid
import yaml
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import pandas as pd
import numpy as np
from faker import Faker

from models import (
    Customer, Contract, Order, OrderItem, ProvisioningEvent,
    Invoice, Payment, Ticket, CustomerSegment, OrderChannel,
    OrderStatus, ProvisioningStatus, ContractStatus, InvoiceStatus,
    PaymentStatus, PaymentMethod, TicketCategory, TicketSeverity,
    TicketStatus, ResolutionCode
)
from rules import DataQualityRules

fake = Faker()
Faker.seed(42)
np.random.seed(42)


class DataGenerator:
    """Main data generator class."""
    
    def __init__(self, config_path: str = "config.yaml"):
        """Initialize generator with configuration."""
        self.config_path = Path(config_path)
        with open(self.config_path, 'r') as f:
            self.config = yaml.safe_load(f)
        
        self.gen_config = self.config['generation']
        self.edge_cases = self.config['edge_cases']
        self.platforms = self.config['platforms']
        
        # Load seed data
        seed_dir = self.config_path.parent / 'seed'
        with open(seed_dir / 'plans.json', 'r') as f:
            self.plans = json.load(f)
        with open(seed_dir / 'skus.json', 'r') as f:
            self.skus = json.load(f)
        with open(seed_dir / 'tax_rates.json', 'r') as f:
            self.tax_rates = {r['state']: r['rate'] for r in json.load(f)}
        
        # Initialize data quality rules
        self.dq_rules = DataQualityRules(self.config)
        
        # State tracking for edge cases
        self.tax_id_registry = {}  # Track tax IDs for duplicates
        self.customer_churn_tracker = {}  # Track churned customers
        self.payment_retry_tracker = {}  # Track payment retries
        
        # Date range
        self.start_date = datetime.strptime(self.gen_config['start_date'], '%Y-%m-%d')
        self.end_date = datetime.strptime(self.gen_config['end_date'], '%Y-%m-%d')
    
    def generate_customers(self) -> pd.DataFrame:
        """Generate customer records with edge cases."""
        num_customers = self.gen_config['num_customers']
        customers = []
        
        segments = [s.value for s in CustomerSegment]
        states = list(self.tax_rates.keys())
        
        for i in range(num_customers):
            customer_id = f"CUST_{str(uuid.uuid4())[:8].upper()}"
            state = np.random.choice(states)
            
            # Generate tax ID with edge case injection
            tax_id = None
            if np.random.random() > self.edge_cases['missing_tax_id']['rate']:
                tax_id = fake.bothify(text='##-#######')
                
                # Duplicate tax ID edge case
                if np.random.random() < self.edge_cases['duplicate_tax_id']['rate']:
                    # Reuse existing tax ID if available
                    if self.tax_id_registry:
                        tax_id = np.random.choice(list(self.tax_id_registry.values()))
                    else:
                        self.tax_id_registry[customer_id] = tax_id
                else:
                    self.tax_id_registry[customer_id] = tax_id
            
            customer = Customer(
                customer_id=customer_id,
                legal_name=fake.company(),
                tax_id=tax_id,
                segment=np.random.choice(segments),
                state=state,
                created_at=fake.date_time_between(
                    start_date=self.start_date - timedelta(days=365),
                    end_date=self.start_date
                )
            )
            customers.append(customer.dict())
        
        return pd.DataFrame(customers)
    
    def generate_contracts(self, customers: pd.DataFrame) -> pd.DataFrame:
        """Generate contract records."""
        contracts = []
        active_plans = [p for p in self.plans if 
                       (self.platforms['premier']['enabled'] and p['is_premier']) or
                       (self.platforms['ssp']['enabled'] and p['is_ssp'])]
        
        for _, customer in customers.iterrows():
            # Some customers may have multiple contracts over time
            num_contracts = np.random.choice([1, 2], p=[0.85, 0.15])
            
            for _ in range(num_contracts):
                contract_id = f"CNT_{str(uuid.uuid4())[:8].upper()}"
                plan = np.random.choice(active_plans)
                
                # Contract dates
                start_date = fake.date_time_between(
                    start_date=customer['created_at'],
                    end_date=self.end_date
                )
                end_date = None
                if np.random.random() < 0.3:  # 30% have end dates
                    end_date = fake.date_time_between(
                        start_date=start_date,
                        end_date=self.end_date
                    )
                
                status = np.random.choice(
                    [ContractStatus.ACTIVE.value, ContractStatus.TERMINATED.value],
                    p=[0.8, 0.2]
                )
                
                contract = Contract(
                    contract_id=contract_id,
                    customer_id=customer['customer_id'],
                    start_date=start_date,
                    end_date=end_date,
                    plan_id=plan['plan_id'],
                    status=status,
                    terms=fake.text(max_nb_chars=100)
                )
                contracts.append(contract.dict())
        
        return pd.DataFrame(contracts)
    
    def generate_orders(
        self,
        customers: pd.DataFrame,
        contracts: pd.DataFrame
    ) -> pd.DataFrame:
        """Generate order records with edge cases."""
        num_orders = self.gen_config['num_orders']
        orders = []
        
        channels = [c.value for c in OrderChannel]
        active_contracts = contracts[contracts['status'] == ContractStatus.ACTIVE.value]
        
        for i in range(num_orders):
            order_id = f"ORD_{str(uuid.uuid4())[:8].upper()}"
            customer = customers.sample(1).iloc[0]
            channel = np.random.choice(channels)
            
            # Missing tax ID edge case (only for specific channels)
            missing_tax_channels = self.edge_cases['missing_tax_id']['channels']
            if channel in missing_tax_channels and np.random.random() < self.edge_cases['missing_tax_id']['rate']:
                # This customer should not have tax_id
                pass  # Already handled in customer generation
            
            # Order date
            order_date = fake.date_time_between(
                start_date=self.start_date,
                end_date=self.end_date
            )
            
            # Contract assignment with edge case
            contract_id = None
            customer_contracts = active_contracts[
                active_contracts['customer_id'] == customer['customer_id']
            ]
            
            if not customer_contracts.empty:
                contract = customer_contracts.sample(1).iloc[0]
                contract_id = contract['contract_id']
                
                # Edge case: contract start date after order date
                if np.random.random() < self.edge_cases['contract_after_order']['rate']:
                    # Create a contract that starts after order
                    contract_start = fake.date_time_between(
                        start_date=order_date,
                        end_date=order_date + timedelta(days=30)
                    )
                    # We'll handle this in contract generation, but flag it here
                    pass
            
            status = np.random.choice(
                [OrderStatus.PENDING.value, OrderStatus.SUBMITTED.value,
                 OrderStatus.COMPLETED.value, OrderStatus.CANCELLED.value],
                p=[0.1, 0.2, 0.65, 0.05]
            )
            
            order = Order(
                order_id=order_id,
                customer_id=customer['customer_id'],
                channel=channel,
                created_at=order_date,
                status=status,
                contract_id=contract_id
            )
            orders.append(order.dict())
        
        return pd.DataFrame(orders)
    
    def generate_order_items(self, orders: pd.DataFrame) -> pd.DataFrame:
        """Generate order item records."""
        order_items = []
        
        for _, order in orders.iterrows():
            # Each order has 1-5 items
            num_items = np.random.randint(1, 6)
            
            for i in range(num_items):
                order_item_id = f"OI_{str(uuid.uuid4())[:8].upper()}"
                sku = np.random.choice(self.skus)
                
                quantity = np.random.randint(1, 10)
                unit_price = sku['base_price']
                if unit_price == 0:  # Base plan - use contract plan price
                    # This would need contract lookup, simplified here
                    unit_price = np.random.uniform(199, 1499)
                
                discount_pct = 0.0
                if np.random.random() < 0.3:  # 30% have discounts
                    discount_pct = np.random.uniform(0.05, 0.25)
                
                order_item = OrderItem(
                    order_item_id=order_item_id,
                    order_id=order['order_id'],
                    sku=sku['sku'],
                    quantity=quantity,
                    unit_price=unit_price,
                    discount_pct=discount_pct
                )
                order_items.append(order_item.dict())
        
        return pd.DataFrame(order_items)
    
    def generate_provisioning_events(
        self,
        orders: pd.DataFrame
    ) -> pd.DataFrame:
        """Generate provisioning event records with SLA edge cases."""
        events = []
        sla_hours = self.edge_cases['provisioning_stuck']['sla_hours']
        stuck_rate = self.edge_cases['provisioning_stuck']['rate']
        
        for _, order in orders.iterrows():
            if order['status'] == OrderStatus.CANCELLED.value:
                continue
            
            # Initial submission event
            event_id = f"PROV_{str(uuid.uuid4())[:8].upper()}"
            events.append({
                'event_id': event_id,
                'order_id': order['order_id'],
                'event_ts': order['created_at'] + timedelta(minutes=np.random.randint(5, 60)),
                'status': ProvisioningStatus.SUBMITTED.value,
                'error_code': None
            })
            
            # Progress events
            if order['status'] != OrderStatus.PENDING.value:
                # In progress event
                in_progress_ts = order['created_at'] + timedelta(
                    hours=np.random.randint(1, 24)
                )
                events.append({
                    'event_id': f"PROV_{str(uuid.uuid4())[:8].upper()}",
                    'order_id': order['order_id'],
                    'event_ts': in_progress_ts,
                    'status': ProvisioningStatus.IN_PROGRESS.value,
                    'error_code': None
                })
                
                # Completion or failure
                is_stuck = np.random.random() < stuck_rate
                if is_stuck:
                    # Stuck in progress beyond SLA
                    final_ts = order['created_at'] + timedelta(
                        hours=sla_hours + np.random.randint(1, 72)
                    )
                    events.append({
                        'event_id': f"PROV_{str(uuid.uuid4())[:8].upper()}",
                        'order_id': order['order_id'],
                        'event_ts': final_ts,
                        'status': ProvisioningStatus.IN_PROGRESS.value,  # Still stuck
                        'error_code': None
                    })
                else:
                    # Normal completion
                    completion_ts = order['created_at'] + timedelta(
                        hours=np.random.randint(2, sla_hours)
                    )
                    final_status = np.random.choice(
                        [ProvisioningStatus.COMPLETED.value, ProvisioningStatus.FAILED.value],
                        p=[0.9, 0.1]
                    )
                    error_code = None
                    if final_status == ProvisioningStatus.FAILED.value:
                        error_code = np.random.choice(['ERR_001', 'ERR_002', 'ERR_003'])
                    
                    events.append({
                        'event_id': f"PROV_{str(uuid.uuid4())[:8].upper()}",
                        'order_id': order['order_id'],
                        'event_ts': completion_ts,
                        'status': final_status,
                        'error_code': error_code
                    })
        
        return pd.DataFrame(events)
    
    def generate_invoices(
        self,
        customers: pd.DataFrame,
        contracts: pd.DataFrame,
        orders: pd.DataFrame
    ) -> pd.DataFrame:
        """Generate invoice records with calculation error edge cases."""
        invoices = []
        months = self.gen_config['months_of_invoices']
        
        # Generate monthly invoices for each customer with active contracts
        active_contracts = contracts[contracts['status'] == ContractStatus.ACTIVE.value]
        
        for _, contract in active_contracts.iterrows():
            customer = customers[customers['customer_id'] == contract['customer_id']].iloc[0]
            plan = next(p for p in self.plans if p['plan_id'] == contract['plan_id'])
            tax_rate = self.tax_rates.get(customer['state'], 0.06)
            
            # Generate invoices for each month
            current_date = self.start_date
            while current_date <= self.end_date:
                period_start = current_date.replace(day=1)
                if current_date.month == 12:
                    period_end = current_date.replace(year=current_date.year + 1, month=1, day=1) - timedelta(days=1)
                else:
                    period_end = current_date.replace(month=current_date.month + 1, day=1) - timedelta(days=1)
                
                invoice_id = f"INV_{str(uuid.uuid4())[:8].upper()}"
                subtotal = plan['monthly_mrc']
                
                # Add order items from this period
                period_orders = orders[
                    (orders['customer_id'] == customer['customer_id']) &
                    (orders['created_at'] >= period_start) &
                    (orders['created_at'] <= period_end)
                ]
                # Simplified: add some variability
                subtotal += np.random.uniform(0, 500)
                
                tax = subtotal * tax_rate
                total = subtotal + tax
                
                # Edge case: invoice calculation error
                if np.random.random() < self.edge_cases['invoice_calculation_error']['rate']:
                    # Introduce calculation error
                    total = subtotal + tax + np.random.uniform(10, 100)  # Wrong total
                
                status = np.random.choice(
                    [InvoiceStatus.ISSUED.value, InvoiceStatus.PAID.value,
                     InvoiceStatus.OVERDUE.value],
                    p=[0.2, 0.7, 0.1]
                )
                
                invoice = Invoice(
                    invoice_id=invoice_id,
                    customer_id=customer['customer_id'],
                    period_start=period_start,
                    period_end=period_end,
                    subtotal=round(subtotal, 2),
                    tax=round(tax, 2),
                    total=round(total, 2),
                    status=status
                )
                invoices.append(invoice.dict())
                
                # Move to next month
                if current_date.month == 12:
                    current_date = current_date.replace(year=current_date.year + 1, month=1)
                else:
                    current_date = current_date.replace(month=current_date.month + 1)
        
        return pd.DataFrame(invoices)
    
    def generate_payments(
        self,
        invoices: pd.DataFrame
    ) -> pd.DataFrame:
        """Generate payment records with retry pattern edge cases."""
        payments = []
        methods = [m.value for m in PaymentMethod]
        retry_rate = self.edge_cases['payment_retry_pattern']['rate']
        
        for _, invoice in invoices.iterrows():
            if invoice['status'] == InvoiceStatus.PAID.value:
                # Generate payment(s)
                invoice_id = invoice['invoice_id']
                
                # Check if this invoice should have retry pattern
                should_retry = np.random.random() < retry_rate
                
                if should_retry:
                    # First attempt: failed
                    payments.append({
                        'payment_id': f"PAY_{str(uuid.uuid4())[:8].upper()}",
                        'invoice_id': invoice_id,
                        'paid_at': invoice['period_end'] + timedelta(days=np.random.randint(1, 5)),
                        'amount': invoice['total'],
                        'method': np.random.choice(methods),
                        'status': PaymentStatus.FAILED.value,
                        'failure_reason': np.random.choice(['insufficient_funds', 'expired_card', 'network_error'])
                    })
                    
                    # Second attempt: failed
                    payments.append({
                        'payment_id': f"PAY_{str(uuid.uuid4())[:8].upper()}",
                        'invoice_id': invoice_id,
                        'paid_at': invoice['period_end'] + timedelta(days=np.random.randint(6, 10)),
                        'amount': invoice['total'],
                        'method': np.random.choice(methods),
                        'status': PaymentStatus.FAILED.value,
                        'failure_reason': np.random.choice(['insufficient_funds', 'expired_card', 'network_error'])
                    })
                    
                    # Third attempt: succeeded
                    payments.append({
                        'payment_id': f"PAY_{str(uuid.uuid4())[:8].upper()}",
                        'invoice_id': invoice_id,
                        'paid_at': invoice['period_end'] + timedelta(days=np.random.randint(11, 15)),
                        'amount': invoice['total'],
                        'method': np.random.choice(methods),
                        'status': PaymentStatus.COMPLETED.value,
                        'failure_reason': None
                    })
                else:
                    # Normal payment
                    payments.append({
                        'payment_id': f"PAY_{str(uuid.uuid4())[:8].upper()}",
                        'invoice_id': invoice_id,
                        'paid_at': invoice['period_end'] + timedelta(days=np.random.randint(0, 3)),
                        'amount': invoice['total'],
                        'method': np.random.choice(methods),
                        'status': PaymentStatus.COMPLETED.value,
                        'failure_reason': None
                    })
        
        return pd.DataFrame(payments)
    
    def generate_tickets(
        self,
        customers: pd.DataFrame,
        orders: pd.DataFrame,
        invoices: pd.DataFrame
    ) -> pd.DataFrame:
        """Generate support ticket records with edge cases."""
        tickets = []
        categories = [c.value for c in TicketCategory]
        severities = [s.value for s in TicketSeverity]
        
        # Generate tickets for a subset of customers
        num_tickets = int(len(customers) * 0.4)  # 40% of customers open tickets
        
        for _ in range(num_tickets):
            ticket_id = f"TKT_{str(uuid.uuid4())[:8].upper()}"
            customer = customers.sample(1).iloc[0]
            
            # Edge case: ticket before order exists
            ticket_before_order = np.random.random() < self.edge_cases['ticket_before_order']['rate']
            
            if ticket_before_order:
                # Create ticket before any order
                ticket_date = fake.date_time_between(
                    start_date=customer['created_at'],
                    end_date=self.start_date
                )
                linked_order_id = None
            else:
                # Normal ticket linked to order or invoice
                customer_orders = orders[orders['customer_id'] == customer['customer_id']]
                if not customer_orders.empty:
                    ticket_date = fake.date_time_between(
                        start_date=customer_orders['created_at'].min(),
                        end_date=self.end_date
                    )
                    linked_order_id = customer_orders.sample(1).iloc[0]['order_id']
                else:
                    ticket_date = fake.date_time_between(
                        start_date=customer['created_at'],
                        end_date=self.end_date
                    )
                    linked_order_id = None
            
            # Link to invoice sometimes
            linked_invoice_id = None
            customer_invoices = invoices[invoices['customer_id'] == customer['customer_id']]
            if not customer_invoices.empty and np.random.random() < 0.3:
                linked_invoice_id = customer_invoices.sample(1).iloc[0]['invoice_id']
            
            category = np.random.choice(categories)
            severity = np.random.choice(severities, p=[0.4, 0.4, 0.15, 0.05])
            
            # Resolution
            status = np.random.choice(
                [TicketStatus.OPEN.value, TicketStatus.IN_PROGRESS.value,
                 TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value],
                p=[0.1, 0.2, 0.5, 0.2]
            )
            
            resolved_at = None
            resolution_code = None
            if status in [TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value]:
                resolved_at = fake.date_time_between(
                    start_date=ticket_date,
                    end_date=min(ticket_date + timedelta(days=30), self.end_date)
                )
                resolution_code = np.random.choice([c.value for c in ResolutionCode])
            
            ticket = Ticket(
                ticket_id=ticket_id,
                customer_id=customer['customer_id'],
                created_at=ticket_date,
                category=category,
                severity=severity,
                linked_order_id=linked_order_id,
                linked_invoice_id=linked_invoice_id,
                status=status,
                resolved_at=resolved_at,
                resolution_code=resolution_code
            )
            tickets.append(ticket.dict())
        
        return pd.DataFrame(tickets)
    
    def generate_all(self) -> Dict[str, pd.DataFrame]:
        """Generate all entities in correct order."""
        print("Generating customers...")
        customers = self.generate_customers()
        
        print("Generating contracts...")
        contracts = self.generate_contracts(customers)
        
        print("Generating orders...")
        orders = self.generate_orders(customers, contracts)
        
        print("Generating order items...")
        order_items = self.generate_order_items(orders)
        
        print("Generating provisioning events...")
        provisioning_events = self.generate_provisioning_events(orders)
        
        print("Generating invoices...")
        invoices = self.generate_invoices(customers, contracts, orders)
        
        print("Generating payments...")
        payments = self.generate_payments(invoices)
        
        print("Generating tickets...")
        tickets = self.generate_tickets(customers, orders, invoices)
        
        return {
            'customers': customers,
            'contracts': contracts,
            'orders': orders,
            'order_items': order_items,
            'provisioning_events': provisioning_events,
            'invoices': invoices,
            'payments': payments,
            'tickets': tickets
        }
    
    def save_outputs(self, data: Dict[str, pd.DataFrame]):
        """Save generated data to output directory."""
        output_dir = Path(self.config_path.parent) / self.config['output']['output_dir']
        output_dir.mkdir(exist_ok=True)
        
        format_type = self.config['output']['format']
        compress = self.config['output'].get('compress', True)
        
        for table_name, df in data.items():
            output_path = output_dir / f"{table_name}.{format_type}"
            
            if format_type == 'parquet':
                df.to_parquet(output_path, compression='snappy' if compress else None, index=False)
            elif format_type == 'csv':
                df.to_csv(output_path, index=False)
            
            print(f"Saved {table_name}: {len(df)} rows to {output_path}")
    
    def validate_and_report(self, data: Dict[str, pd.DataFrame]) -> pd.DataFrame:
        """Run validation and generate report."""
        print("\nRunning data quality validation...")
        report = self.dq_rules.generate_validation_report(**data)
        
        print("\nValidation Report:")
        print(report.to_string(index=False))
        
        passed = report['passed'].sum()
        total = len(report)
        print(f"\nValidation: {passed}/{total} rules passed")
        
        return report


if __name__ == "__main__":
    import sys
    from pathlib import Path
    
    # Handle running from data_factory directory or project root
    config_path = Path(__file__).parent / "config.yaml"
    if not config_path.exists():
        config_path = Path(__file__).parent.parent / "data_factory" / "config.yaml"
    
    generator = DataGenerator(str(config_path))
    data = generator.generate_all()
    generator.save_outputs(data)
    report = generator.validate_and_report(data)

