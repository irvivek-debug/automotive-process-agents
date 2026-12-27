SELECT s.shipment_id, s.part_id, p.supplier_code, s.delay_hours, s.customs_status, s.quality_gate_status
FROM supply_shipments s
JOIN supply_suppliers p ON p.supplier_id = s.supplier_id
WHERE s.delay_hours > 0
ORDER BY s.delay_hours DESC
