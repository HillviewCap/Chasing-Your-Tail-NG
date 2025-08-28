# CYT Network Backup & Remote Processing Setup

This guide explains how to set up automatic backup of Kismet data to a network share and offload processing to a more powerful computer.

## Architecture Overview

```
Raspberry Pi (Data Collection)          Network Share              Powerful PC (Processing)
┌─────────────────────┐                ┌─────────────┐           ┌──────────────────────┐
│ Kismet → Database   │                │\\OFFICEPC\   │           │ remote_processor.py  │
│ backup_to_network.sh│────Hourly───▶  │cyt-backup\  │  ◀────────│ Monitors & Processes │
│ Lightweight CYT GUI │                │ [Pi Data]   │           │ Generates Reports    │
└─────────────────────┘                └─────────────┘           └──────────────────────┘
```

## Quick Start

### 1. On the Raspberry Pi

The backup system is already configured with your share path `\\OFFICEPC\cyt-backup`.

#### Update SMB Credentials (if needed)
Edit `.cyt_backup_credentials` if your share requires authentication:
```bash
nano .cyt_backup_credentials
```
Format:
```
username=your_username
password=your_password
domain=WORKGROUP
```

#### Test the Backup
```bash
./backup_to_network.sh
```

#### Enable Automatic Hourly Backup
```bash
# Copy systemd files
sudo cp cyt-backup.service /etc/systemd/system/
sudo cp cyt-backup.timer /etc/systemd/system/

# Enable and start the timer
sudo systemctl daemon-reload
sudo systemctl enable cyt-backup.timer
sudo systemctl start cyt-backup.timer

# Check status
sudo systemctl status cyt-backup.timer
sudo systemctl list-timers | grep cyt
```

### 2. On the Powerful Computer (OFFICEPC)

#### Prerequisites
1. Ensure the share `\\OFFICEPC\cyt-backup` is accessible
2. Install Python 3.8+ and required packages:
```bash
pip install sqlite3 simplekml
```

#### Setup Remote Processor
1. Copy these files from the Pi to your processing computer:
   - `remote_processor.py`
   - `surveillance_analyzer.py`
   - `surveillance_detector.py`
   - `probe_analyzer.py`
   - `gps_tracker.py`
   - `secure_database.py`
   - `secure_ignore_loader.py`
   - `input_validation.py`

2. Place them in a directory on your processing computer (e.g., `C:\CYT-Processor\`)

3. Run the processor:
```bash
# Windows
cd C:\CYT-Processor
python remote_processor.py --base-path "\\OFFICEPC\cyt-backup"

# Linux (if share is mounted)
cd /path/to/cyt-processor
python3 remote_processor.py --base-path /mnt/cyt-backup
```

#### Run as Windows Service (Optional)
Use NSSM (Non-Sucking Service Manager) to run as a Windows service:
1. Download NSSM: https://nssm.cc/download
2. Install the service:
```cmd
nssm install CYT-Processor "C:\Python39\python.exe" "C:\CYT-Processor\remote_processor.py" "--base-path" "C:\cyt-backup"
nssm start CYT-Processor
```

## Configuration Options

### config.json (on Pi)
```json
{
  "network_backup": {
    "enabled": true,                    # Enable/disable backup
    "share_type": "smb",                # "smb" or "nfs"
    "share_path": "//OFFICEPC/cyt-backup",
    "credentials_file": ".cyt_backup_credentials",
    "bandwidth_limit": 0,                # KB/s, 0 = unlimited
    "backup_interval_minutes": 60,       # How often to backup
    "remote_processing": {
      "enabled": true,
      "check_interval": 300              # Seconds between checks
    }
  }
}
```

### remote_config.json (on Processing Computer)
```json
{
  "check_interval": 300,          # Seconds between checking for new data
  "max_processing_threads": 1,     # Parallel processing threads
  "enable_wigle_lookups": false    # Enable WiGLE API lookups
}
```

## Directory Structure on Network Share

```
\\OFFICEPC\cyt-backup\
├── raspberrypi/                        # Or hostname of your Pi
│   ├── kismet_databases/               # Backed up .kismet files
│   ├── kml_files/                      # KML visualizations
│   ├── logs/                           # CYT logs
│   ├── reports/                        # Probe analysis reports
│   ├── surveillance_reports/           # Surveillance detection reports
│   ├── processed_surveillance_reports/ # Results from remote processor
│   ├── config/                         # Backed up configs
│   ├── backup_metadata.txt            # Backup information
│   ├── processing_summary.json        # Processing results summary
│   └── .processing_complete           # Flag file when done
└── processing_logs/                    # Remote processor logs
```

## Monitoring & Troubleshooting

### On the Pi
```bash
# Check backup logs
ls -la backup_logs/
tail -f backup_logs/backup_*.log

# Check systemd timer
sudo systemctl status cyt-backup.timer
journalctl -u cyt-backup.service -f

# Test mount manually
sudo mkdir -p /mnt/test
sudo mount -t cifs //OFFICEPC/cyt-backup /mnt/test -o guest
ls -la /mnt/test
sudo umount /mnt/test
```

### On the Processing Computer
```bash
# Check processor logs
tail -f processing_logs/processor_*.log

# Check processing status
cat raspberrypi/processing_summary.json

# Run single processing (no loop)
python remote_processor.py --base-path . --once
```

## Bandwidth Considerations

- Kismet databases can be 50-100MB each
- Set `bandwidth_limit` in config.json to prevent network saturation
- Example: `"bandwidth_limit": 500` limits to 500 KB/s

## Security Notes

1. **Credentials**: Store in `.cyt_backup_credentials` with 600 permissions
2. **Network**: Use VPN or local network only, avoid internet exposure
3. **Share Permissions**: Set read/write for backup user only
4. **Firewall**: SMB uses port 445, ensure it's open between Pi and PC

## Manual Backup Command

Run backup immediately:
```bash
./backup_to_network.sh
```

## Restore from Backup

To restore data from backup:
```bash
# Restore Kismet databases
cp /mnt/cyt-backup/$(hostname)/kismet_databases/*.kismet /home/kali/kismet_logs/

# Restore reports
cp -r /mnt/cyt-backup/$(hostname)/reports/* ./reports/
cp -r /mnt/cyt-backup/$(hostname)/surveillance_reports/* ./surveillance_reports/
```

## Benefits

1. **Pi Performance**: Frees up CPU/memory for data collection
2. **Automatic Backup**: Hourly backups protect against SD card failure  
3. **Powerful Processing**: Complex analysis runs on desktop/server
4. **Centralized Data**: Multiple Pis can backup to same share
5. **Historical Analysis**: Process weeks of data without impacting collection

## Next Steps

After setup:
1. Monitor first few backups to ensure they work
2. Check processing results in `processing_summary.json`
3. Adjust backup frequency if needed
4. Consider setting up alerting for surveillance detections