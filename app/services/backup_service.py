# services/backup_service.py
import shutil
from datetime import datetime
import schedule
import time

class BackupService:
    @staticmethod
    def create_backup():
        """Create database backup"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_file = f"backups/tradeflow_backup_{timestamp}.bak"
        
        # Create backup directory if not exists
        os.makedirs('backups', exist_ok=True)
        
        # SQL Server backup
        backup_query = f"""
        BACKUP DATABASE TradeFlowPro
        TO DISK = '{backup_file}'
        WITH FORMAT, COMPRESSION,
        MEDIANAME = 'TradeFlowBackup',
        NAME = 'Full Backup of TradeFlowPro';
        """
        
        try:
            db.execute_command(backup_query)
            
            # Also backup important files
            shutil.copy2('app/config.py', f'backups/config_{timestamp}.py')
            shutil.copy2('app/database.py', f'backups/database_{timestamp}.py')
            
            # Log backup
            log_activity(None, 'Database backup created', 'System', 
                        {'backup_file': backup_file})
            
            # Clean old backups (keep last 30 days)
            BackupService.clean_old_backups()
            
            return backup_file
        except Exception as e:
            print(f"Backup error: {e}")
            return None
    
    @staticmethod
    def schedule_backups():
        """Schedule automatic backups"""
        # Daily backup at 2 AM
        schedule.every().day.at("02:00").do(BackupService.create_backup)
        
        # Weekly full backup on Sunday
        schedule.every().sunday.at("03:00").do(BackupService.create_full_backup)
        
        # Run scheduler in background thread
        def run_scheduler():
            while True:
                schedule.run_pending()
                time.sleep(60)
        
        Thread(target=run_scheduler, daemon=True).start()