# services/export_service.py
import pandas as pd
import io
from flask import send_file

class ExportService:
    @staticmethod
    def export_to_excel(data, filename, sheet_name='Sheet1'):
        """Export data to Excel"""
        df = pd.DataFrame(data)
        output = io.BytesIO()
        
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name=sheet_name, index=False)
        
        output.seek(0)
        return send_file(
            output,
            download_name=f"{filename}_{datetime.now().strftime('%Y%m%d')}.xlsx",
            as_attachment=True,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
    
    @staticmethod
    def export_to_csv(data, filename):
        """Export data to CSV"""
        df = pd.DataFrame(data)
        output = io.StringIO()
        df.to_csv(output, index=False)
        output.seek(0)
        
        return send_file(
            io.BytesIO(output.getvalue().encode()),
            download_name=f"{filename}_{datetime.now().strftime('%Y%m%d')}.csv",
            as_attachment=True,
            mimetype='text/csv'
        )