"""
Data quality rules and validation logic for the test data factory.
"""
from typing import Dict, List, Tuple
import pandas as pd
from datetime import datetime, timedelta


class DataQualityRules:
    """Data quality validation rules."""
    
    def __init__(self, config: Dict):
        self.config = config
        self.dq_config = config.get('data_quality', {})
        self.edge_cases = config.get('edge_cases', {})
    
    def validate_referential_integrity(
        self,
        customers: pd.DataFrame,
        contracts: pd.DataFrame,
        orders: pd.DataFrame,
        order_items: pd.DataFrame,
        provisioning_events: pd.DataFrame,
        invoices: pd.DataFrame,
        payments: pd.DataFrame,
        tickets: pd.DataFrame
    ) -> List[Tuple[str, bool, str]]:
        """Validate referential integrity across all tables."""
        results = []
        
        # Orders must reference valid customers
        if not orders.empty:
            invalid_customer_refs = orders[~orders['customer_id'].isin(customers['customer_id'])]
            results.append((
                "orders.customer_id references",
                invalid_customer_refs.empty,
                f"{len(invalid_customer_refs)} invalid customer references"
            ))
        
        # Order items must reference valid orders
        if not order_items.empty:
            invalid_order_refs = order_items[~order_items['order_id'].isin(orders['order_id'])]
            results.append((
                "order_items.order_id references",
                invalid_order_refs.empty,
                f"{len(invalid_order_refs)} invalid order references"
            ))
        
        # Contracts must reference valid customers and plans
        if not contracts.empty:
            invalid_customer_refs = contracts[~contracts['customer_id'].isin(customers['customer_id'])]
            results.append((
                "contracts.customer_id references",
                invalid_customer_refs.empty,
                f"{len(invalid_customer_refs)} invalid customer references"
            ))
        
        # Provisioning events must reference valid orders
        if not provisioning_events.empty:
            invalid_order_refs = provisioning_events[~provisioning_events['order_id'].isin(orders['order_id'])]
            results.append((
                "provisioning_events.order_id references",
                invalid_order_refs.empty,
                f"{len(invalid_order_refs)} invalid order references"
            ))
        
        # Invoices must reference valid customers
        if not invoices.empty:
            invalid_customer_refs = invoices[~invoices['customer_id'].isin(customers['customer_id'])]
            results.append((
                "invoices.customer_id references",
                invalid_customer_refs.empty,
                f"{len(invalid_customer_refs)} invalid customer references"
            ))
        
        # Payments must reference valid invoices
        if not payments.empty:
            invalid_invoice_refs = payments[~payments['invoice_id'].isin(invoices['invoice_id'])]
            results.append((
                "payments.invoice_id references",
                invalid_invoice_refs.empty,
                f"{len(invalid_invoice_refs)} invalid invoice references"
            ))
        
        # Tickets must reference valid customers
        if not tickets.empty:
            invalid_customer_refs = tickets[~tickets['customer_id'].isin(customers['customer_id'])]
            results.append((
                "tickets.customer_id references",
                invalid_customer_refs.empty,
                f"{len(invalid_customer_refs)} invalid customer references"
            ))
        
        return results
    
    def validate_business_rules(
        self,
        customers: pd.DataFrame,
        contracts: pd.DataFrame,
        orders: pd.DataFrame,
        invoices: pd.DataFrame,
        payments: pd.DataFrame
    ) -> List[Tuple[str, bool, str]]:
        """Validate business logic rules."""
        results = []
        
        # Tax ID requirement (with edge case exception)
        if self.dq_config.get('require_tax_id', True):
            missing_tax_id = customers[customers['tax_id'].isna() | (customers['tax_id'] == '')]
            # Allow edge case percentage
            edge_case_rate = self.edge_cases.get('missing_tax_id', {}).get('rate', 0)
            expected_missing = int(len(customers) * edge_case_rate)
            tolerance = max(1, int(len(customers) * 0.01))  # 1% tolerance
            actual_missing = len(missing_tax_id)
            is_valid = abs(actual_missing - expected_missing) <= tolerance
            results.append((
                "tax_id requirement",
                is_valid,
                f"{actual_missing} missing (expected ~{expected_missing})"
            ))
        
        # Invoice reconciliation
        if not invoices.empty:
            tolerance = self.dq_config.get('invoice_reconciliation_tolerance', 0.01)
            invoices['calculated_total'] = invoices['subtotal'] + invoices['tax']
            invoices['reconciliation_diff'] = abs(invoices['total'] - invoices['calculated_total'])
            failed_reconciliation = invoices[invoices['reconciliation_diff'] > tolerance]
            
            # Allow edge case percentage
            edge_case_rate = self.edge_cases.get('invoice_calculation_error', {}).get('rate', 0)
            expected_failures = int(len(invoices) * edge_case_rate)
            tolerance_count = max(1, int(len(invoices) * 0.01))
            actual_failures = len(failed_reconciliation)
            is_valid = abs(actual_failures - expected_failures) <= tolerance_count
            
            results.append((
                "invoice reconciliation",
                is_valid,
                f"{actual_failures} failed (expected ~{expected_failures}, tolerance: ${tolerance})"
            ))
        
        # Contract start date before order date (with edge case exception)
        if not orders.empty and not contracts.empty:
            orders_with_contracts = orders[orders['contract_id'].notna()].merge(
                contracts[['contract_id', 'start_date']],
                on='contract_id',
                how='left'
            )
            if not orders_with_contracts.empty:
                invalid_dates = orders_with_contracts[
                    orders_with_contracts['start_date'] > orders_with_contracts['created_at']
                ]
                edge_case_rate = self.edge_cases.get('contract_after_order', {}).get('rate', 0)
                expected_invalid = int(len(orders_with_contracts) * edge_case_rate)
                tolerance = max(1, int(len(orders_with_contracts) * 0.01))
                actual_invalid = len(invalid_dates)
                is_valid = abs(actual_invalid - expected_invalid) <= tolerance
                results.append((
                    "contract start date before order",
                    is_valid,
                    f"{actual_invalid} invalid (expected ~{expected_invalid})"
                ))
        
        return results
    
    def validate_provisioning_sla(
        self,
        provisioning_events: pd.DataFrame,
        orders: pd.DataFrame
    ) -> List[Tuple[str, bool, str]]:
        """Validate provisioning SLA compliance."""
        results = []
        
        if provisioning_events.empty or orders.empty:
            return results
        
        # Merge to get order creation time
        events_with_orders = provisioning_events.merge(
            orders[['order_id', 'created_at']],
            on='order_id',
            how='left'
        )
        
        # Calculate time to completion
        completed_events = events_with_orders[
            events_with_orders['status'] == 'completed'
        ].copy()
        
        if not completed_events.empty:
            completed_events['time_to_complete'] = (
                completed_events['event_ts'] - completed_events['created_at']
            ).dt.total_seconds() / 3600  # hours
            
            sla_hours = self.edge_cases.get('provisioning_stuck', {}).get('sla_hours', 48)
            sla_breaches = completed_events[completed_events['time_to_complete'] > sla_hours]
            
            # Check for stuck in_progress
            in_progress_events = events_with_orders[
                events_with_orders['status'] == 'in_progress'
            ].copy()
            if not in_progress_events.empty:
                in_progress_events['hours_since_order'] = (
                    datetime.now() - in_progress_events['created_at']
                ).dt.total_seconds() / 3600
                stuck_events = in_progress_events[in_progress_events['hours_since_order'] > sla_hours]
                
                edge_case_rate = self.edge_cases.get('provisioning_stuck', {}).get('rate', 0)
                expected_stuck = int(len(provisioning_events) * edge_case_rate)
                tolerance = max(1, int(len(provisioning_events) * 0.01))
                actual_stuck = len(stuck_events)
                is_valid = abs(actual_stuck - expected_stuck) <= tolerance
                
                results.append((
                    "provisioning SLA compliance",
                    is_valid,
                    f"{actual_stuck} stuck beyond SLA (expected ~{expected_stuck})"
                ))
        
        return results
    
    def generate_validation_report(
        self,
        customers: pd.DataFrame,
        contracts: pd.DataFrame,
        orders: pd.DataFrame,
        order_items: pd.DataFrame,
        provisioning_events: pd.DataFrame,
        invoices: pd.DataFrame,
        payments: pd.DataFrame,
        tickets: pd.DataFrame
    ) -> pd.DataFrame:
        """Generate comprehensive validation report."""
        all_results = []
        
        # Referential integrity
        all_results.extend(self.validate_referential_integrity(
            customers, contracts, orders, order_items,
            provisioning_events, invoices, payments, tickets
        ))
        
        # Business rules
        all_results.extend(self.validate_business_rules(
            customers, contracts, orders, invoices, payments
        ))
        
        # SLA compliance
        all_results.extend(self.validate_provisioning_sla(
            provisioning_events, orders
        ))
        
        # Create report DataFrame
        report = pd.DataFrame(all_results, columns=['rule', 'passed', 'details'])
        return report

