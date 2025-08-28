#!/usr/bin/env python3
"""
Integrated Surveillance Analysis Tool for CYT
Combines GPS tracking, device detection, and KML export for stalking/surveillance detection
"""
import argparse
import glob
import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path

from surveillance_detector import SurveillanceDetector, load_appearances_from_kismet
from gps_tracker import GPSTracker, KMLExporter, simulate_gps_data
from secure_credentials import secure_config_loader

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('surveillance_analysis.log'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

class SurveillanceAnalyzer:
    """Main surveillance analysis orchestrator"""
    
    def __init__(self, config_path: str = 'config.json'):
        # Load secure configuration
        os.environ['CYT_TEST_MODE'] = 'true'  # For non-interactive mode
        self.config, self.credential_manager = secure_config_loader(config_path)
        
        # Initialize components
        self.detector = SurveillanceDetector(self.config)
        self.gps_tracker = GPSTracker(self.config)
        self.kml_exporter = KMLExporter()
        
        # Analysis settings
        self.analysis_window_hours = 24  # Analyze last 24 hours by default
        
    def analyze_kismet_data(self, kismet_db_path: str = None, 
                          gps_data: list = None) -> dict:
        """Perform complete surveillance analysis on Kismet data"""
        
        print("🔍 Starting Surveillance Analysis...")
        print("=" * 50)
        
        # Find all Kismet databases from past 24 hours
        if not kismet_db_path:
            db_pattern = self.config['paths']['kismet_logs']
            all_db_files = glob.glob(db_pattern)
            if not all_db_files:
                raise FileNotFoundError(f"No Kismet database found at: {db_pattern}")
            
            # Filter to databases modified in the past 24 hours
            import sqlite3
            current_time = time.time()
            hours_24_ago = current_time - (self.analysis_window_hours * 3600)
            
            recent_db_files = [db for db in all_db_files if os.path.getmtime(db) >= hours_24_ago]
            recent_db_files = sorted(recent_db_files, key=os.path.getmtime, reverse=True)
            
            if not recent_db_files:
                print(f"⚠️ No databases found from past {self.analysis_window_hours} hours, using most recent")
                kismet_db_path = max(all_db_files, key=os.path.getmtime)
            else:
                print(f"📊 Found {len(recent_db_files)} databases from past {self.analysis_window_hours} hours:")
                total_gps_coords = 0
                for db_file in recent_db_files:
                    try:
                        conn = sqlite3.connect(db_file)
                        cursor = conn.cursor()
                        cursor.execute("SELECT COUNT(*) FROM devices WHERE avg_lat != 0 AND avg_lon != 0")
                        gps_count = cursor.fetchone()[0]
                        conn.close()
                        print(f"   📁 {os.path.basename(db_file)}: {gps_count} GPS locations")
                        total_gps_coords += gps_count
                    except:
                        print(f"   ❌ {os.path.basename(db_file)}: Error reading")
                
                print(f"🛰️ Total GPS coordinates across all databases: {total_gps_coords}")
                # We'll process all recent databases, not just one
                kismet_db_path = recent_db_files  # Pass list instead of single file
        
        # Handle multiple database files
        db_files_to_process = kismet_db_path if isinstance(kismet_db_path, list) else [kismet_db_path]
        print(f"📊 Processing {len(db_files_to_process)} Kismet database(s)")
        
        # Load GPS data (real, simulated, or extract from Kismet)
        if gps_data:
            print(f"🛰️ Loading {len(gps_data)} GPS coordinates...")
            for lat, lon, name in gps_data:
                location_id = self.gps_tracker.add_gps_reading(lat, lon, location_name=name)
                print(f"   📍 {name}: {lat:.4f}, {lon:.4f} -> {location_id}")
        else:
            # Extract REAL GPS trail from snapshots table (not device averages)
            print("🛰️ Extracting GPS breadcrumb trail from Kismet databases...")
            try:
                import sqlite3
                import math
                all_gps_snapshots = []
                
                # Collect GPS snapshots from all databases
                for db_file in db_files_to_process:
                    try:
                        conn = sqlite3.connect(db_file)
                        cursor = conn.cursor()
                        
                        # Get ACTUAL GPS trail from snapshots table
                        cursor.execute("""
                            SELECT lat, lon, ts_sec
                            FROM snapshots 
                            WHERE lat != 0 AND lon != 0 
                            ORDER BY ts_sec
                        """)
                        
                        db_snapshots = cursor.fetchall()
                        
                        if db_snapshots:
                            print(f"   📁 {os.path.basename(db_file)}: {len(db_snapshots)} GPS snapshots")
                            all_gps_snapshots.extend(db_snapshots)
                        
                        conn.close()
                        
                    except Exception as e:
                        print(f"   ❌ Error reading {os.path.basename(db_file)}: {e}")
                        continue
                
                if all_gps_snapshots:
                    # Sort all snapshots by timestamp
                    all_gps_snapshots.sort(key=lambda x: x[2])
                    print(f"📍 Total GPS snapshots: {len(all_gps_snapshots)}")
                    
                    # Cluster GPS points into locations (stationary periods)
                    gps_data = []
                    self.gps_clusters = []  # Store clusters for device correlation
                    
                    current_cluster = []
                    cluster_center_lat = None
                    cluster_center_lon = None
                    location_counter = 1
                    
                    # Clustering parameters
                    CLUSTER_RADIUS_M = 100  # Consider same location if within 100m
                    MIN_CLUSTER_DURATION = 30  # Minimum 30 seconds to be considered a stop
                    
                    for lat, lon, timestamp in all_gps_snapshots:
                        if not current_cluster:
                            # Start new cluster
                            current_cluster = [(lat, lon, timestamp)]
                            cluster_center_lat = lat
                            cluster_center_lon = lon
                        else:
                            # Check distance from cluster center
                            distance = math.sqrt(
                                (lat - cluster_center_lat)**2 + 
                                (lon - cluster_center_lon)**2
                            ) * 111000  # Rough conversion to meters
                            
                            if distance <= CLUSTER_RADIUS_M:
                                # Add to current cluster
                                current_cluster.append((lat, lon, timestamp))
                                # Update cluster center (running average)
                                cluster_center_lat = sum(p[0] for p in current_cluster) / len(current_cluster)
                                cluster_center_lon = sum(p[1] for p in current_cluster) / len(current_cluster)
                            else:
                                # Check if cluster is significant (duration check)
                                cluster_duration = current_cluster[-1][2] - current_cluster[0][2]
                                
                                if cluster_duration >= MIN_CLUSTER_DURATION and len(current_cluster) >= 3:
                                    # This is a significant location (stayed for 30+ seconds)
                                    location_name = f"Location_{location_counter}"
                                    
                                    # Store cluster info for device correlation
                                    self.gps_clusters.append({
                                        'name': location_name,
                                        'lat': cluster_center_lat,
                                        'lon': cluster_center_lon,
                                        'start_time': current_cluster[0][2],
                                        'end_time': current_cluster[-1][2],
                                        'points': len(current_cluster)
                                    })
                                    
                                    # Add to GPS tracker
                                    location_id = self.gps_tracker.add_gps_reading(
                                        cluster_center_lat, 
                                        cluster_center_lon, 
                                        location_name=location_name
                                    )
                                    
                                    duration_min = cluster_duration / 60
                                    print(f"   📍 {location_name}: {cluster_center_lat:.6f}, {cluster_center_lon:.6f} "
                                          f"({duration_min:.1f} min, {len(current_cluster)} points)")
                                    
                                    gps_data.append((cluster_center_lat, cluster_center_lon, location_name))
                                    location_counter += 1
                                
                                # Start new cluster
                                current_cluster = [(lat, lon, timestamp)]
                                cluster_center_lat = lat
                                cluster_center_lon = lon
                    
                    # Handle last cluster
                    if current_cluster:
                        cluster_duration = current_cluster[-1][2] - current_cluster[0][2]
                        if cluster_duration >= MIN_CLUSTER_DURATION and len(current_cluster) >= 3:
                            location_name = f"Location_{location_counter}"
                            
                            self.gps_clusters.append({
                                'name': location_name,
                                'lat': cluster_center_lat,
                                'lon': cluster_center_lon,
                                'start_time': current_cluster[0][2],
                                'end_time': current_cluster[-1][2],
                                'points': len(current_cluster)
                            })
                            
                            location_id = self.gps_tracker.add_gps_reading(
                                cluster_center_lat, 
                                cluster_center_lon, 
                                location_name=location_name
                            )
                            
                            duration_min = cluster_duration / 60
                            print(f"   📍 {location_name}: {cluster_center_lat:.6f}, {cluster_center_lon:.6f} "
                                  f"({duration_min:.1f} min, {len(current_cluster)} points)")
                            
                            gps_data.append((cluster_center_lat, cluster_center_lon, location_name))
                    
                    print(f"🛰️ Detected {len(gps_data)} stationary locations from GPS trail")
                    
                    # Store all GPS snapshots for device correlation
                    self.all_gps_snapshots = all_gps_snapshots
                    
                else:
                    print("⚠️ No GPS coordinates found in any Kismet database - using single location mode")
                    location_id = "unknown_location"
                    self.gps_clusters = []
                    self.all_gps_snapshots = []
                    
            except Exception as e:
                print(f"❌ Error extracting GPS from Kismet: {e}")
                print("⚠️ Using single location mode")
                location_id = "unknown_location"
                self.gps_clusters = []
                self.all_gps_snapshots = []
        
        # Load device appearances from Kismet databases with proper GPS correlation
        print("📡 Loading device appearances and correlating with GPS locations...")
        total_count = 0
        
        if gps_data and hasattr(self, 'gps_clusters'):
            # Load devices and correlate with actual GPS locations using timestamps
            for db_file in db_files_to_process:
                db_count = self._load_appearances_with_proper_gps(db_file)
                print(f"   📁 {os.path.basename(db_file)}: {db_count} device appearances")
                total_count += db_count
        else:
            # Load from all databases without GPS correlation
            for db_file in db_files_to_process:
                db_count = load_appearances_from_kismet(db_file, self.detector, "unknown_location")
                print(f"   📁 {os.path.basename(db_file)}: {db_count} device appearances")
                total_count += db_count
        
        print(f"✅ Total device appearances loaded: {total_count:,}")
        
        # Perform surveillance detection
        print("\\n🚨 Analyzing for surveillance patterns...")
        suspicious_devices = self.detector.analyze_surveillance_patterns()
        
        if suspicious_devices:
            print(f"⚠️ Found {len(suspicious_devices)} potentially suspicious devices!")
            print("\\nTop suspicious devices:")
            for i, device in enumerate(suspicious_devices[:5], 1):
                print(f"  {i}. {device.mac} (Score: {device.persistence_score:.2f})")
                print(f"     Appearances: {device.total_appearances}, Locations: {len(device.locations_seen)}")
                for reason in device.reasons[:2]:  # Show top 2 reasons
                    print(f"     • {reason}")
                print()
        else:
            print("✅ No suspicious surveillance patterns detected")
        
        # Generate reports
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Generate surveillance report
        report_file = f"surveillance_reports/surveillance_report_{timestamp}.md"
        html_file = f"surveillance_reports/surveillance_report_{timestamp}.html"
        print(f"\\n📝 Generating surveillance reports:")
        print(f"   📄 Markdown: {report_file}")
        print(f"   🌐 HTML: {html_file}")
        surveillance_report = self.detector.generate_surveillance_report(report_file)
        
        # Generate KML file if GPS data available
        kml_file = None
        if gps_data:
            kml_file = f"kml_files/surveillance_analysis_{timestamp}.kml"
            print(f"🗺️ Generating KML visualization: {kml_file}")
            self.kml_exporter.generate_kml(self.gps_tracker, suspicious_devices, kml_file)
            print(f"   Open in Google Earth to visualize device tracking patterns")
        
        # Analysis summary
        multi_location_devices = self.gps_tracker.get_devices_across_locations()
        location_sessions = self.gps_tracker.get_location_history()
        
        results = {
            'total_devices': total_count,
            'suspicious_devices': len(suspicious_devices),
            'high_persistence_devices': len([d for d in suspicious_devices if d.persistence_score > 0.8]),
            'multi_location_devices': len(multi_location_devices),
            'location_sessions': len(location_sessions),
            'report_file': report_file,
            'kml_file': kml_file,
            'suspicious_device_list': suspicious_devices
        }
        
        return results
    
    def generate_demo_analysis(self) -> dict:
        """Generate analysis using simulated GPS data for demo purposes"""
        print("🎯 Generating BlackHat Arsenal Demo Analysis...")
        print("Using simulated GPS route with real Kismet data")
        
        # Use simulated GPS route
        gps_route = simulate_gps_data()
        
        # Perform analysis
        results = self.analyze_kismet_data(gps_data=gps_route)
        
        print("\\n🎪 Demo Analysis Complete!")
        print("=" * 50)
        print(f"📊 Analysis Results:")
        print(f"   Total Devices: {results['total_devices']:,}")
        print(f"   Suspicious Devices: {results['suspicious_devices']}")
        print(f"   High Threat: {results['high_threat_devices']}")
        print(f"   Multi-Location Devices: {results['multi_location_devices']}")
        print(f"   Location Sessions: {results['location_sessions']}")
        print(f"\\n📁 Generated Files:")
        print(f"   📝 Report: {results['report_file']}")
        if results['kml_file']:
            print(f"   🗺️ KML: {results['kml_file']}")
        
        return results
    
    def analyze_for_stalking(self, min_persistence_score: float = 0.7) -> list:
        """Specifically analyze for stalking patterns"""
        suspicious_devices = self.detector.analyze_surveillance_patterns()
        
        # Filter for high-threat stalking indicators
        stalking_candidates = []
        for device in suspicious_devices:
            if device.persistence_score >= min_persistence_score:
                # Additional stalking-specific checks
                locations = len(device.locations_seen)
                appearances = device.total_appearances
                
                # Stalking indicators:
                # - Appears at 3+ different locations
                # - High frequency of appearances
                # - Spans multiple days
                time_span = device.last_seen - device.first_seen
                time_span_hours = time_span.total_seconds() / 3600
                
                stalking_score = 0
                stalking_reasons = []
                
                if locations >= 3:
                    stalking_score += 0.4
                    stalking_reasons.append(f"Follows across {locations} locations")
                
                if appearances >= 10:
                    stalking_score += 0.3
                    stalking_reasons.append(f"High frequency ({appearances} appearances)")
                
                if time_span_hours >= 24:
                    stalking_score += 0.3
                    stalking_reasons.append(f"Persistent over {time_span_hours/24:.1f} days")
                
                if stalking_score >= 0.6:
                    device.stalking_score = stalking_score
                    device.stalking_reasons = stalking_reasons
                    stalking_candidates.append(device)
        
        return stalking_candidates
    
    def export_results_json(self, results: dict, output_file: str) -> None:
        """Export analysis results to JSON for further processing"""
        
        # Convert device objects to serializable format
        serializable_results = results.copy()
        if 'suspicious_device_list' in results:
            device_list = []
            for device in results['suspicious_device_list']:
                device_dict = {
                    'mac': device.mac,
                    'persistence_score': device.persistence_score,
                    'total_appearances': device.total_appearances,
                    'locations_seen': device.locations_seen,
                    'reasons': device.reasons,
                    'first_seen': device.first_seen.isoformat(),
                    'last_seen': device.last_seen.isoformat()
                }
                device_list.append(device_dict)
            serializable_results['suspicious_device_list'] = device_list
        
        with open(output_file, 'w') as f:
            json.dump(serializable_results, f, indent=2)
        
        print(f"📊 Results exported to JSON: {output_file}")
    
    def _load_appearances_with_proper_gps(self, db_path: str) -> int:
        """Load device appearances and correlate with GPS locations based on timestamps"""
        import sqlite3
        import json
        
        try:
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                
                # First try to get precise GPS from packets table
                print(f"      Attempting precise GPS correlation using packets table...")
                cursor.execute("""
                    SELECT COUNT(*) FROM packets 
                    WHERE lat != 0 AND lon != 0
                """)
                packet_gps_count = cursor.fetchone()[0]
                
                if packet_gps_count > 0:
                    print(f"      Found {packet_gps_count} packets with GPS data - using precise correlation")
                    # Use packets table for precise correlation
                    return self._load_with_packet_gps(conn, db_path)
                else:
                    print(f"      No packet GPS data - using timestamp-based correlation")
                
                # Fall back to timestamp-based correlation
                cursor.execute("""
                    SELECT devmac, first_time, last_time, type, device 
                    FROM devices 
                    WHERE last_time > 0
                    ORDER BY last_time DESC
                """)
                
                rows = cursor.fetchall()
                count = 0
                location_counts = {}
                
                for row in rows:
                    mac, first_time, last_time, device_type, device_json = row
                    
                    # Find which location this device was detected at
                    location_id = self._find_location_for_timestamp(first_time)
                    
                    if location_id not in location_counts:
                        location_counts[location_id] = 0
                    location_counts[location_id] += 1
                    
                    # Extract SSIDs from device JSON
                    ssids_probed = []
                    try:
                        device_data = json.loads(device_json)
                        dot11_device = device_data.get('dot11.device', {})
                        if dot11_device:
                            probe_record = dot11_device.get('dot11.device.last_probed_ssid_record', {})
                            ssid = probe_record.get('dot11.probedssid.ssid')
                            if ssid:
                                ssids_probed = [ssid]
                    except (json.JSONDecodeError, KeyError):
                        pass
                    
                    # Add to surveillance detector with proper location
                    self.detector.add_device_appearance(
                        mac=mac,
                        timestamp=first_time,
                        location_id=location_id,
                        ssids_probed=ssids_probed,
                        device_type=device_type
                    )
                    
                    # Also add to GPS tracker with the correct location
                    if hasattr(self.gps_tracker, 'location_sessions'):
                        for session in self.gps_tracker.location_sessions:
                            if session.session_id == location_id:
                                old_location = self.gps_tracker.current_location
                                self.gps_tracker.current_location = session
                                self.gps_tracker.add_device_at_current_location(mac)
                                self.gps_tracker.current_location = old_location
                                break
                    
                    count += 1
                
                # Report device distribution across locations
                if location_counts:
                    print(f"      Device distribution:")
                    for loc_id, loc_count in sorted(location_counts.items()):
                        if loc_id != 'in_transit':
                            print(f"        • {loc_id}: {loc_count} devices")
                    if 'in_transit' in location_counts:
                        print(f"        • In transit: {location_counts['in_transit']} devices")
                
                logger.info(f"Loaded {count} device appearances from {db_path}")
                return count
                
        except Exception as e:
            logger.error(f"Error loading from Kismet database: {e}")
            return 0
    
    def _find_location_for_timestamp(self, timestamp: int) -> str:
        """Find which GPS location a device was detected at based on timestamp"""
        if not hasattr(self, 'gps_clusters') or not self.gps_clusters:
            return "unknown_location"
        
        # Check if timestamp falls within any cluster
        for cluster in self.gps_clusters:
            if cluster['start_time'] <= timestamp <= cluster['end_time']:
                return cluster['name']
        
        # If not in a cluster, it was detected while in transit
        # Find the nearest cluster
        min_diff = float('inf')
        nearest_location = "in_transit"
        
        for cluster in self.gps_clusters:
            # Check distance to cluster time window
            if timestamp < cluster['start_time']:
                diff = cluster['start_time'] - timestamp
            elif timestamp > cluster['end_time']:
                diff = timestamp - cluster['end_time']
            else:
                diff = 0
            
            if diff < min_diff:
                min_diff = diff
                # If within 5 minutes of a cluster, associate with that location
                if diff < 300:  # 5 minutes
                    nearest_location = cluster['name']
        
        return nearest_location
    
    def _load_with_packet_gps(self, conn, db_path: str) -> int:
        """Load devices using precise GPS from packets table"""
        import json
        cursor = conn.cursor()
        
        # Get devices with their exact GPS locations from packets
        cursor.execute("""
            SELECT DISTINCT 
                d.devmac, 
                d.first_time,
                d.type, 
                d.device,
                p.lat,
                p.lon,
                p.ts_sec
            FROM devices d
            JOIN packets p ON (
                d.devmac = p.sourcemac OR 
                d.devmac = p.destmac OR 
                d.devmac = p.transmac
            )
            WHERE p.lat != 0 AND p.lon != 0
                AND d.last_time > 0
            GROUP BY d.devmac
            ORDER BY p.ts_sec
        """)
        
        rows = cursor.fetchall()
        count = 0
        location_counts = {}
        processed_macs = set()
        
        for row in rows:
            mac, first_time, device_type, device_json, lat, lon, timestamp = row
            
            # Skip if we've already processed this MAC
            if mac in processed_macs:
                continue
            processed_macs.add(mac)
            
            # Find which location cluster this GPS point belongs to
            location_id = self._find_location_for_gps(lat, lon, timestamp)
            
            if location_id not in location_counts:
                location_counts[location_id] = 0
            location_counts[location_id] += 1
            
            # Extract SSIDs
            ssids_probed = []
            try:
                device_data = json.loads(device_json)
                dot11_device = device_data.get('dot11.device', {})
                if dot11_device:
                    probe_record = dot11_device.get('dot11.device.last_probed_ssid_record', {})
                    ssid = probe_record.get('dot11.probedssid.ssid')
                    if ssid:
                        ssids_probed = [ssid]
            except (json.JSONDecodeError, KeyError):
                pass
            
            # Add device appearance with precise location
            self.detector.add_device_appearance(
                mac=mac,
                timestamp=timestamp,
                location_id=location_id,
                ssids_probed=ssids_probed,
                device_type=device_type
            )
            
            count += 1
        
        # Also load devices that don't have packet GPS data
        cursor.execute("""
            SELECT devmac, first_time, last_time, type, device
            FROM devices
            WHERE devmac NOT IN (
                SELECT DISTINCT d.devmac
                FROM devices d
                JOIN packets p ON (
                    d.devmac = p.sourcemac OR 
                    d.devmac = p.destmac OR 
                    d.devmac = p.transmac
                )
                WHERE p.lat != 0 AND p.lon != 0
            )
            AND last_time > 0
        """)
        
        no_gps_devices = cursor.fetchall()
        
        for row in no_gps_devices:
            mac, first_time, last_time, device_type, device_json = row
            
            # Use timestamp-based correlation for devices without packet GPS
            location_id = self._find_location_for_timestamp(first_time)
            
            if location_id not in location_counts:
                location_counts[location_id] = 0
            location_counts[location_id] += 1
            
            # Extract SSIDs
            ssids_probed = []
            try:
                device_data = json.loads(device_json)
                dot11_device = device_data.get('dot11.device', {})
                if dot11_device:
                    probe_record = dot11_device.get('dot11.device.last_probed_ssid_record', {})
                    ssid = probe_record.get('dot11.probedssid.ssid')
                    if ssid:
                        ssids_probed = [ssid]
            except (json.JSONDecodeError, KeyError):
                pass
            
            self.detector.add_device_appearance(
                mac=mac,
                timestamp=first_time,
                location_id=location_id,
                ssids_probed=ssids_probed,
                device_type=device_type
            )
            
            count += 1
        
        # Report distribution
        if location_counts:
            print(f"      Device distribution across locations:")
            for loc_id, loc_count in sorted(location_counts.items()):
                if loc_id != 'in_transit':
                    print(f"        • {loc_id}: {loc_count} devices")
            if 'in_transit' in location_counts:
                print(f"        • In transit: {location_counts['in_transit']} devices")
        
        return count
    
    def _find_location_for_gps(self, lat: float, lon: float, timestamp: int) -> str:
        """Find which location cluster a GPS coordinate belongs to"""
        import math
        
        if not hasattr(self, 'gps_clusters') or not self.gps_clusters:
            return "unknown_location"
        
        # First check if it's within time window of any cluster
        for cluster in self.gps_clusters:
            if cluster['start_time'] <= timestamp <= cluster['end_time']:
                # Check if GPS is close to cluster center
                distance = math.sqrt(
                    (lat - cluster['lat'])**2 + 
                    (lon - cluster['lon'])**2
                ) * 111000  # Convert to meters
                
                if distance <= 200:  # Within 200m of cluster center
                    return cluster['name']
        
        # Not in any cluster time window, find nearest by distance
        min_distance = float('inf')
        nearest_location = "in_transit"
        
        for cluster in self.gps_clusters:
            distance = math.sqrt(
                (lat - cluster['lat'])**2 + 
                (lon - cluster['lon'])**2
            ) * 111000
            
            if distance < min_distance:
                min_distance = distance
                if distance <= 500:  # Within 500m, likely same location
                    nearest_location = cluster['name']
        
        return nearest_location
    
    def _load_appearances_with_gps(self, db_path: str, location_id: str) -> int:
        """Load device appearances and register them with GPS tracker"""
        import sqlite3
        import json
        
        try:
            with sqlite3.connect(db_path) as conn:
                cursor = conn.cursor()
                
                # Get all devices with timestamps
                cursor.execute("""
                    SELECT devmac, last_time, type, device 
                    FROM devices 
                    WHERE last_time > 0
                    ORDER BY last_time DESC
                """)
                
                rows = cursor.fetchall()
                count = 0
                
                # Set current location in GPS tracker for device correlation
                if hasattr(self.gps_tracker, 'location_sessions') and self.gps_tracker.location_sessions:
                    # Find the location session that matches our location_id
                    for session in self.gps_tracker.location_sessions:
                        if session.session_id == location_id:
                            self.gps_tracker.current_location = session
                            break
                
                for row in rows:
                    mac, timestamp, device_type, device_json = row
                    
                    # Extract SSIDs from device JSON
                    ssids_probed = []
                    try:
                        device_data = json.loads(device_json)
                        dot11_device = device_data.get('dot11.device', {})
                        if dot11_device:
                            probe_record = dot11_device.get('dot11.device.last_probed_ssid_record', {})
                            ssid = probe_record.get('dot11.probedssid.ssid')
                            if ssid:
                                ssids_probed = [ssid]
                    except (json.JSONDecodeError, KeyError):
                        pass
                    
                    # Add to surveillance detector
                    self.detector.add_device_appearance(
                        mac=mac,
                        timestamp=timestamp,
                        location_id=location_id,
                        ssids_probed=ssids_probed,
                        device_type=device_type
                    )
                    
                    # Also add to GPS tracker if current location is set
                    if self.gps_tracker.current_location:
                        self.gps_tracker.add_device_at_current_location(mac)
                    
                    count += 1
                
                logger.info(f"Loaded {count} device appearances from {db_path}")
                return count
                
        except Exception as e:
            logger.error(f"Error loading from Kismet database: {e}")
            return 0

def main():
    """Main CLI interface"""
    parser = argparse.ArgumentParser(description='CYT Surveillance Analysis Tool')
    parser.add_argument('--demo', action='store_true', 
                       help='Run demo analysis with simulated GPS data')
    parser.add_argument('--kismet-db', type=str,
                       help='Path to specific Kismet database file')
    parser.add_argument('--gps-file', type=str,
                       help='JSON file with GPS coordinates')
    parser.add_argument('--stalking-only', action='store_true',
                       help='Focus analysis on stalking detection')
    parser.add_argument('--output-json', type=str,
                       help='Export results to JSON file')
    parser.add_argument('--min-threat', type=float, default=0.5,
                       help='Minimum threat score for reporting (default: 0.5)')
    
    args = parser.parse_args()
    
    try:
        analyzer = SurveillanceAnalyzer()
        
        if args.demo:
            results = analyzer.generate_demo_analysis()
        else:
            # Load GPS data if provided
            gps_data = None
            if args.gps_file:
                with open(args.gps_file, 'r') as f:
                    gps_data = json.load(f)
            
            results = analyzer.analyze_kismet_data(
                kismet_db_path=args.kismet_db,
                gps_data=gps_data
            )
        
        # Stalking-specific analysis
        if args.stalking_only:
            stalking_devices = analyzer.analyze_for_stalking(args.min_threat)
            if stalking_devices:
                print(f"\\n🚨 STALKING ALERT: {len(stalking_devices)} devices with stalking patterns!")
                for device in stalking_devices:
                    print(f"   ⚠️ {device.mac} (Stalking Score: {device.stalking_score:.2f})")
                    for reason in device.stalking_reasons:
                        print(f"      • {reason}")
            else:
                print("\\n✅ No stalking patterns detected")
        
        # Export JSON if requested
        if args.output_json:
            analyzer.export_results_json(results, args.output_json)
        
        print("\\n🔒 Analysis complete! Stay safe out there.")
        
    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0

if __name__ == '__main__':
    exit(main())