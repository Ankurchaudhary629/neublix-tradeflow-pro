# services/pdf_service.py
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib.styles import getSampleStyleSheet

class PDFService:
    @staticmethod
    def generate_sales_report(sales_data, filename="sales_report.pdf"):
        """Generate professional PDF sales report"""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4)
        
        # Create story
        story = []
        styles = getSampleStyleSheet()
        
        # Title
        story.append(Paragraph("Sales Report - TradeFlow Pro", styles['Title']))
        story.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", styles['Normal']))
        
        # Create table
        data = [['Invoice', 'Customer', 'Date', 'Amount', 'Status']]
        for sale in sales_data:
            data.append([
                sale.get('invoice_number', ''),
                sale.get('customer_name', ''),
                sale.get('invoice_date', ''),
                f"₹{sale.get('total_amount', 0):,.2f}",
                sale.get('status', '')
            ])
        
        table = Table(data)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 14),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        
        story.append(table)
        doc.build(story)
        buffer.seek(0)
        
        return buffer