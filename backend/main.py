from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import asyncio
import time
import concurrent.futures
import threading
from typing import List, Dict, Set, Optional
import psutil
import socket
import ipaddress
import subprocess
import platform
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# Try to import scapy for packet capture
try:
    from scapy.all import sniff, IP, TCP, UDP, ICMP, get_if_list, get_if_addr
    SCAPY_AVAILABLE = True
except ImportError:
    SCAPY_AVAILABLE = False
    print("Scapy not available. Packet capture disabled. Install scapy for per-device bandwidth monitoring.")
except Exception as e:
    SCAPY_AVAILABLE = False
    print(f"Scapy import error: {e}. Packet capture disabled.")

app = FastAPI(title="Network Monitoring API")

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    """Initialize packet capture on startup"""
    interface, ip, netmask = get_local_network()
    if interface:
        print(f"🌐 Detected network interface: {interface} ({ip})")
        if SCAPY_AVAILABLE:
            # Try to start packet capture
            success = start_packet_capture(interface)
            if success:
                print("✅ Packet capture enabled - bandwidth monitoring available for all devices")
            else:
                print("⚠️  Packet capture not available - bandwidth monitoring limited to local machine")
                print("   Run with sudo/admin privileges to enable full bandwidth monitoring")
        else:
            print("⚠️  Scapy not installed - bandwidth monitoring limited to local machine")
            print("   Install scapy: pip install scapy")
    else:
        print("⚠️  Could not detect network interface")

# Store active WebSocket connections
active_connections: List[WebSocket] = []

# Store device information
devices: Dict[str, Dict] = {}
bandwidth_history: Dict[str, List[Dict]] = defaultdict(list)

# Network interface to monitor
monitored_interface = None

# Cache for network scanning to avoid too frequent scans
last_scan_time = 0
scan_cache_duration = 10  # Cache scan results for 10 seconds
cached_devices: List[Dict] = []
scanning_in_progress = False

# Packet capture for bandwidth monitoring per device
traffic_stats: Dict[str, Dict] = defaultdict(lambda: {"bytes_sent": 0, "bytes_recv": 0, "packets_sent": 0, "packets_recv": 0})
traffic_stats_lock = threading.Lock()
packet_capture_thread = None
packet_capture_running = False
packet_capture_enabled = False
packets_captured = 0
packets_processed = 0

def get_local_network():
    """Get the local network interface and IP range"""
    interfaces = psutil.net_if_addrs()
    for interface_name, addrs in interfaces.items():
        for addr in addrs:
            if addr.family == socket.AF_INET and not addr.address.startswith('127.'):
                ip = addr.address
                netmask = addr.netmask
                # Calculate network range
                return interface_name, ip, netmask
    return None, None, None

def calculate_network_range(ip: str, netmask: str) -> List[str]:
    """Calculate list of IP addresses in the network range"""
    try:
        network = ipaddress.IPv4Network(f"{ip}/{netmask}", strict=False)
        # Limit to first 254 hosts to avoid scanning too many IPs
        hosts = list(network.hosts())[:254]
        return [str(host) for host in hosts]
    except Exception as e:
        print(f"Error calculating network range: {e}")
        return []

def get_mac_from_arp(ip: str) -> Optional[str]:
    """Get MAC address for an IP from ARP table"""
    try:
        if platform.system() == "Darwin":
            result = subprocess.run(
                ['arp', '-n', ip],
                capture_output=True,
                text=True,
                timeout=1
            )
            if result.returncode == 0 and result.stdout:
                parts = result.stdout.split()
                if len(parts) >= 4:
                    return parts[3]
        elif platform.system() == "Linux":
            result = subprocess.run(
                ['arp', '-n', ip],
                capture_output=True,
                text=True,
                timeout=1
            )
            if result.returncode == 0 and result.stdout:
                parts = result.stdout.split()
                if len(parts) >= 4:
                    return parts[2]
    except Exception:
        pass
    return None

def ping_host(ip: str, timeout: float = 0.5) -> bool:
    """Ping a host to check if it's alive"""
    try:
        if platform.system() == "Darwin":
            # macOS ping - use -W for timeout in milliseconds, -c for count
            # -W 1000 means wait 1 second for response
            result = subprocess.run(
                ['ping', '-c', '1', '-W', '1000', ip],
                capture_output=True,
                timeout=timeout + 0.5,
                stderr=subprocess.DEVNULL
            )
            return result.returncode == 0
        elif platform.system() == "Linux":
            # Linux ping - -W is timeout in seconds
            result = subprocess.run(
                ['ping', '-c', '1', '-W', '1', ip],
                capture_output=True,
                timeout=timeout + 0.5,
                stderr=subprocess.DEVNULL
            )
            return result.returncode == 0
        else:
            # Windows or other - try standard ping
            result = subprocess.run(
                ['ping', '-n', '1', '-w', '1000', ip],
                capture_output=True,
                timeout=timeout + 0.5,
                stderr=subprocess.DEVNULL
            )
            return result.returncode == 0
    except (subprocess.TimeoutExpired, Exception):
        return False

def get_arp_table_devices() -> Dict[str, Dict]:
    """Get devices from ARP table with better error handling"""
    arp_devices = {}
    try:
        # Use shorter timeout and non-blocking approach
        if platform.system() == "Darwin":
            result = subprocess.run(
                ['arp', '-a'],
                capture_output=True,
                text=True,
                timeout=2  # Reduced timeout
            )
        else:
            result = subprocess.run(
                ['arp', '-a'],
                capture_output=True,
                text=True,
                timeout=2
            )
        
        if result.returncode != 0:
            return arp_devices
        
        for line in result.stdout.split('\n'):
            if '(' not in line or ')' not in line:
                continue
            try:
                parts = line.split()
                if platform.system() == "Darwin":
                    if len(parts) < 4:
                        continue
                    ip_addr = parts[1].strip('()')
                    mac_addr = parts[3]
                    hostname = parts[0] if parts[0] != '?' else ip_addr
                else:
                    if len(parts) < 4:
                        continue
                    ip_addr = parts[1].strip('()')
                    mac_addr = parts[3]
                    hostname = parts[0] if parts[0] != '?' else ip_addr
                
                # Validate IP
                try:
                    socket.inet_aton(ip_addr)
                    arp_devices[ip_addr] = {
                        "ip": ip_addr,
                        "mac": mac_addr,
                        "hostname": hostname,
                    }
                except socket.error:
                    continue
            except (IndexError, ValueError):
                continue
    except subprocess.TimeoutExpired:
        print("ARP table scan timed out (this is okay, continuing with ping scan)")
    except Exception as e:
        print(f"Error reading ARP table: {e}")
    
    return arp_devices

def scan_network_range(ip_list: List[str], max_workers: int = 20) -> Set[str]:
    """Scan network range using ping to find active devices"""
    active_ips = set()
    
    def check_ip(ip: str) -> Optional[str]:
        if ping_host(ip, timeout=0.3):  # Reduced timeout for faster scanning
            return ip
        return None
    
    # Use thread pool for concurrent ping scanning
    # Limit overall timeout to prevent hanging
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks
            futures = {executor.submit(check_ip, ip): ip for ip in ip_list}
            completed = 0
            max_time = time.time() + 15  # Maximum 15 seconds for scan
            
            # Process completed futures
            for future in concurrent.futures.as_completed(futures, timeout=15):
                if time.time() > max_time:
                    break
                try:
                    result = future.result(timeout=0.5)
                    if result:
                        active_ips.add(result)
                    completed += 1
                except (concurrent.futures.TimeoutError, Exception):
                    completed += 1
                    pass
                
                # Cancel remaining if we've found enough or timed out
                if completed >= len(ip_list) or time.time() > max_time:
                    for f in futures:
                        f.cancel()
                    break
    except concurrent.futures.TimeoutError:
        print("Ping scan timed out, using results found so far")
    except Exception as e:
        print(f"Error during ping scan: {e}")
    
    return active_ips

def get_hostname(ip: str) -> str:
    """Try to get hostname for an IP address"""
    try:
        hostname, _, _ = socket.gethostbyaddr(ip)
        return hostname
    except Exception:
        return ip

# Cache for local network info to avoid repeated calls in packet handler
_cached_network_info = None
_cached_network_info_time = 0
NETWORK_INFO_CACHE_TTL = 60  # Cache for 60 seconds

def _get_cached_network_info():
    """Get cached network info, refreshing if needed"""
    global _cached_network_info, _cached_network_info_time
    current_time = time.time()
    
    if _cached_network_info is None or (current_time - _cached_network_info_time) > NETWORK_INFO_CACHE_TTL:
        interface, local_ip, netmask = get_local_network()
        if interface and local_ip and netmask:
            try:
                local_network = ipaddress.IPv4Network(f"{local_ip}/{netmask}", strict=False)
                _cached_network_info = (local_ip, local_network)
                _cached_network_info_time = current_time
            except:
                return None, None
        else:
            return None, None
    
    return _cached_network_info

def packet_handler(packet):
    """Handle captured packets to track bandwidth per device"""
    global traffic_stats, packets_captured, packets_processed
    
    packets_captured += 1
    
    try:
        if not packet.haslayer(IP):
            return
        
        packets_processed += 1
        ip_layer = packet[IP]
        src_ip = ip_layer.src
        dst_ip = ip_layer.dst
        
        # Get cached local network info
        local_ip, local_network = _get_cached_network_info()
        if not local_ip or not local_network:
            return
        
        # Calculate packet size (IP payload + headers)
        # Use IP layer length for accurate size
        try:
            packet_size = ip_layer.len
        except:
            packet_size = len(packet)
        
        # Check if source or destination is in our local network
        try:
            src_in_network = ipaddress.IPv4Address(src_ip) in local_network
            dst_in_network = ipaddress.IPv4Address(dst_ip) in local_network
        except:
            return
        
        # Use lock to prevent race conditions (minimize lock time)
        # Track traffic for devices in our network
        # For each packet: src sends, dst receives
        if src_in_network and src_ip != local_ip:
            # This device is sending data (upload)
            with traffic_stats_lock:
                traffic_stats[src_ip]["bytes_sent"] += packet_size
                traffic_stats[src_ip]["packets_sent"] += 1
        
        if dst_in_network and dst_ip != local_ip:
            # This device is receiving data (download)
            with traffic_stats_lock:
                traffic_stats[dst_ip]["bytes_recv"] += packet_size
                traffic_stats[dst_ip]["packets_recv"] += 1
            
    except Exception as e:
        # Log first few errors for debugging
        if packets_processed < 10:
            print(f"Packet processing error: {e}")
        pass

def start_packet_capture(interface_name: str):
    """Start packet capture in a separate thread"""
    global packet_capture_running, packet_capture_enabled
    
    if not SCAPY_AVAILABLE:
        print("⚠️  Scapy not available. Install scapy for per-device bandwidth monitoring:")
        print("   pip install scapy")
        return False
    
    if packet_capture_running:
        return True
    
    packet_capture_enabled = True
    
    def should_stop(packet):
        """Stop filter that checks the global flag"""
        global packet_capture_enabled
        return not packet_capture_enabled
    
    def capture_thread():
        global packet_capture_running, packet_capture_enabled, packets_captured, packets_processed
        packet_capture_running = True
        last_log_time = time.time()
        
        try:
            print(f"📡 Starting packet capture on interface {interface_name}...")
            print("   This enables bandwidth monitoring for all devices on your network.")
            print("   Note: On switched networks, you may only see traffic to/from this machine.")
            
            # Periodic logging function
            def log_stats(pkt):
                nonlocal last_log_time
                current_time = time.time()
                # Log every 30 seconds
                if current_time - last_log_time > 30:
                    print(f"📊 Packet capture stats: {packets_captured} captured, {packets_processed} processed, {len(traffic_stats)} devices with traffic")
                    last_log_time = current_time
                return False  # Don't stop
            
            # Use store=0 to avoid storing packets in memory (just process them)
            # Use prn to process each packet
            # Set promiscuous mode to capture all packets on the network
            # Use a separate function for stop_filter to avoid closure issues
            sniff(iface=interface_name, prn=packet_handler, store=0, promisc=True, stop_filter=should_stop)
        except PermissionError:
            print("❌ Permission denied: Packet capture requires root/admin privileges.")
            print("   On macOS/Linux, run with: sudo python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000")
            print("   Or grant network permissions to the application.")
            packet_capture_running = False
            packet_capture_enabled = False
        except OSError as e:
            if "Operation not permitted" in str(e) or "permission denied" in str(e).lower():
                print("❌ Permission denied: Packet capture requires root/admin privileges.")
                print("   On macOS, you may need to grant Full Disk Access or run with sudo.")
            else:
                print(f"❌ Error starting packet capture: {e}")
            packet_capture_running = False
            packet_capture_enabled = False
        except Exception as e:
            print(f"❌ Error starting packet capture: {e}")
            import traceback
            traceback.print_exc()
            packet_capture_running = False
            packet_capture_enabled = False
    
    try:
        thread = threading.Thread(target=capture_thread, daemon=True)
        thread.start()
        # Give it a moment to start and check if it's actually running
        time.sleep(2)
        if packet_capture_running:
            print("✅ Packet capture started successfully")
            # Print initial stats after 5 seconds
            def print_initial_stats():
                time.sleep(5)
                if packet_capture_running:
                    print(f"📊 Initial capture stats: {packets_captured} packets captured, {packets_processed} processed")
                    if len(traffic_stats) > 0:
                        print(f"   Found traffic from {len(traffic_stats)} device(s)")
                    else:
                        print("   ⚠️  No traffic detected yet. This is normal if devices are idle.")
                        print("   ⚠️  On switched networks, you may only see traffic to/from this machine.")
            threading.Thread(target=print_initial_stats, daemon=True).start()
        return packet_capture_running
    except Exception as e:
        print(f"❌ Error creating packet capture thread: {e}")
        packet_capture_enabled = False
        return False

def stop_packet_capture():
    """Stop packet capture"""
    global packet_capture_running, packet_capture_enabled
    packet_capture_enabled = False
    packet_capture_running = False

def scan_network(force_full_scan: bool = False):
    """Scan the network for devices using multiple methods"""
    global last_scan_time, cached_devices, scanning_in_progress
    
    current_time = time.time()
    
    # Use cache if available and recent (unless forced)
    if not force_full_scan and (current_time - last_scan_time) < scan_cache_duration and cached_devices:
        return cached_devices
    
    # Prevent multiple simultaneous scans
    if scanning_in_progress:
        return cached_devices if cached_devices else []
    
    scanning_in_progress = True
    interface, ip, netmask = get_local_network()
    
    if not interface or not ip:
        scanning_in_progress = False
        return []
    
    discovered_devices = []
    discovered_ips: Set[str] = set()
    
    # Get current network statistics
    net_io = psutil.net_io_counters(pernic=True)
    
    # Add local machine
    if interface in net_io:
        stats = net_io[interface]
        discovered_devices.append({
            "ip": ip,
            "mac": get_mac_from_arp(ip) or "00:00:00:00:00:00",
            "hostname": socket.gethostname(),
            "interface": interface,
            "bytes_sent": stats.bytes_sent,
            "bytes_recv": stats.bytes_recv,
            "packets_sent": stats.packets_sent,
            "packets_recv": stats.packets_recv,
            "last_seen": datetime.now().isoformat(),
            "is_local": True
        })
        discovered_ips.add(ip)
    
    # Method 1: Get devices from ARP table (fast, but only shows recently active devices)
    print("Scanning ARP table...")
    arp_devices = get_arp_table_devices()
    for ip_addr, device_info in arp_devices.items():
        if ip_addr not in discovered_ips and ip_addr != ip:
            discovered_devices.append({
                "ip": ip_addr,
                "mac": device_info.get("mac", "Unknown"),
                "hostname": device_info.get("hostname", ip_addr),
                "interface": interface,
                "bytes_sent": 0,
                "bytes_recv": 0,
                "packets_sent": 0,
                "packets_recv": 0,
                "last_seen": datetime.now().isoformat(),
                "is_local": False
            })
            discovered_ips.add(ip_addr)
    
    # Method 2: Ping scan to discover more devices (slower but more comprehensive)
    # Only do full ping scan every 60 seconds or when forced to avoid being too aggressive
    should_ping_scan = force_full_scan or (current_time - last_scan_time) > 60
    
    if should_ping_scan and netmask:
        print("Performing ping scan to discover devices...")
        try:
            network_ips = calculate_network_range(ip, netmask)
            if network_ips:
                # Limit to reasonable number of IPs for faster scanning
                # For typical home networks, scan up to 50 IPs
                if len(network_ips) > 50:
                    # For larger networks, sample IPs but prioritize lower IPs (usually routers, servers)
                    import random
                    # Take first 25 (often routers, servers) + random 25
                    priority_ips = network_ips[:25]
                    remaining_ips = network_ips[25:]
                    if len(remaining_ips) > 25:
                        sampled = random.sample(remaining_ips, 25)
                        network_ips = priority_ips + sampled
                    else:
                        network_ips = priority_ips + remaining_ips
                
                # Use fewer workers to be less aggressive
                active_ips = scan_network_range(network_ips, max_workers=20)
                
                # Add newly discovered devices
                for ip_addr in active_ips:
                    if ip_addr not in discovered_ips and ip_addr != ip:
                        # Get MAC address from ARP (might not be available immediately)
                        mac_addr = get_mac_from_arp(ip_addr)
                        if not mac_addr:
                            # Try ARP table again after a short delay
                            time.sleep(0.1)
                            mac_addr = get_mac_from_arp(ip_addr) or "Unknown"
                        
                        hostname = get_hostname(ip_addr)
                        
                        discovered_devices.append({
                            "ip": ip_addr,
                            "mac": mac_addr,
                            "hostname": hostname,
                            "interface": interface,
                            "bytes_sent": 0,
                            "bytes_recv": 0,
                            "packets_sent": 0,
                            "packets_recv": 0,
                            "last_seen": datetime.now().isoformat(),
                            "is_local": False
                        })
                        discovered_ips.add(ip_addr)
        except Exception as e:
            print(f"Error during ping scan: {e}")
    
    # Update cache
    last_scan_time = current_time
    cached_devices = discovered_devices
    scanning_in_progress = False
    
    print(f"Discovered {len(discovered_devices)} devices")
    return discovered_devices

def get_bandwidth_usage():
    """Get current bandwidth usage per device"""
    global traffic_stats
    
    net_io = psutil.net_io_counters(pernic=True)
    interface, ip, netmask = get_local_network()
    
    current_time = time.time()
    bandwidth_data = {}
    
    # Handle local machine (use psutil for accuracy)
    if interface and interface in net_io:
        stats = net_io[interface]
        device_key = ip
        
        # Calculate bandwidth if we have previous data
        if device_key in devices:
            old_stats = devices[device_key].get('last_stats', {})
            time_diff = current_time - devices[device_key].get('last_update', current_time)
            
            if time_diff > 0 and old_stats:
                bytes_sent_rate = (stats.bytes_sent - old_stats.get('bytes_sent', 0)) / time_diff
                bytes_recv_rate = (stats.bytes_recv - old_stats.get('bytes_recv', 0)) / time_diff
                
                bandwidth_data[device_key] = {
                    "upload_speed": bytes_sent_rate,
                    "download_speed": bytes_recv_rate,
                    "upload_speed_mbps": (bytes_sent_rate * 8) / (1024 * 1024),
                    "download_speed_mbps": (bytes_recv_rate * 8) / (1024 * 1024),
                    "total_bytes_sent": stats.bytes_sent,
                    "total_bytes_recv": stats.bytes_recv,
                }
        
        # Update device stats
        devices[device_key] = devices.get(device_key, {})
        devices[device_key]['last_stats'] = {
            'bytes_sent': stats.bytes_sent,
            'bytes_recv': stats.bytes_recv,
            'packets_sent': stats.packets_sent,
            'packets_recv': stats.packets_recv,
        }
        devices[device_key]['last_update'] = current_time
    
    # Handle other devices using packet capture data
    if packet_capture_enabled and packet_capture_running:
        # Get a snapshot of traffic stats with lock
        with traffic_stats_lock:
            traffic_snapshot = dict(traffic_stats)
        
        # Calculate bandwidth for each device based on packet capture
        for device_ip, stats in traffic_snapshot.items():
            if device_ip == ip:  # Skip local machine (handled above)
                continue
            
            bytes_sent = stats.get('bytes_sent', 0)
            bytes_recv = stats.get('bytes_recv', 0)
            
            # Get previous stats for this device
            if device_ip in devices:
                old_sent = devices[device_ip].get('last_traffic_sent', bytes_sent)
                old_recv = devices[device_ip].get('last_traffic_recv', bytes_recv)
                old_time = devices[device_ip].get('last_traffic_update', current_time)
                
                time_diff = max(current_time - old_time, 0.1)  # Avoid division by zero
                
                # Calculate rate of change (bytes per second)
                sent_rate = max(0, (bytes_sent - old_sent) / time_diff)
                recv_rate = max(0, (bytes_recv - old_recv) / time_diff)
                
                bandwidth_data[device_ip] = {
                    "upload_speed": sent_rate,
                    "download_speed": recv_rate,
                    "upload_speed_mbps": (sent_rate * 8) / (1024 * 1024),
                    "download_speed_mbps": (recv_rate * 8) / (1024 * 1024),
                    "total_bytes_sent": bytes_sent,
                    "total_bytes_recv": bytes_recv,
                }
                
                # Update stored stats
                devices[device_ip]['last_traffic_sent'] = bytes_sent
                devices[device_ip]['last_traffic_recv'] = bytes_recv
                devices[device_ip]['last_traffic_update'] = current_time
            else:
                # New device from traffic stats, initialize with zero rates
                bandwidth_data[device_ip] = {
                    "upload_speed": 0,
                    "download_speed": 0,
                    "upload_speed_mbps": 0,
                    "download_speed_mbps": 0,
                    "total_bytes_sent": bytes_sent,
                    "total_bytes_recv": bytes_recv,
                }
                # Initialize device entry if it doesn't exist
                if device_ip not in devices:
                    devices[device_ip] = {}
                devices[device_ip]['last_traffic_sent'] = bytes_sent
                devices[device_ip]['last_traffic_recv'] = bytes_recv
                devices[device_ip]['last_traffic_update'] = current_time
    
    # For devices that don't have traffic stats yet (newly discovered but no traffic captured)
    # Initialize with zero bandwidth if packet capture is available
    # This ensures all discovered devices show bandwidth info (even if 0)
    if packet_capture_enabled and packet_capture_running:
        for device_key in devices:
            if device_key != ip and device_key not in bandwidth_data:
                # Device discovered but no traffic captured yet
                bandwidth_data[device_key] = {
                    "upload_speed": 0,
                    "download_speed": 0,
                    "upload_speed_mbps": 0,
                    "download_speed_mbps": 0,
                    "total_bytes_sent": 0,
                    "total_bytes_recv": 0,
                }
                # Initialize traffic tracking
                if 'last_traffic_sent' not in devices[device_key]:
                    devices[device_key]['last_traffic_sent'] = 0
                    devices[device_key]['last_traffic_recv'] = 0
                    devices[device_key]['last_traffic_update'] = current_time
    
    return bandwidth_data

@app.get("/api/devices")
async def get_devices(force_scan: bool = False):
    """Get all discovered devices"""
    discovered = scan_network(force_full_scan=force_scan)
    
    # Update devices dictionary
    for device in discovered:
        device_key = device['ip']
        if device_key not in devices:
            devices[device_key] = device
        else:
            # Update but preserve existing bandwidth data if available
            existing_bandwidth = devices[device_key].get('upload_speed')
            devices[device_key].update(device)
            if existing_bandwidth is not None:
                devices[device_key]['upload_speed'] = existing_bandwidth
                devices[device_key]['download_speed'] = devices[device_key].get('download_speed', 0)
    
    # Add bandwidth data
    bandwidth_data = get_bandwidth_usage()
    for device in discovered:
        device_key = device['ip']
        if device_key in bandwidth_data:
            device.update(bandwidth_data[device_key])
            devices[device_key].update(bandwidth_data[device_key])
    
    return {"devices": list(devices.values())}

@app.post("/api/scan")
async def trigger_scan():
    """Manually trigger a full network scan"""
    discovered = scan_network(force_full_scan=True)
    return {"devices": discovered, "count": len(discovered)}

@app.get("/api/packet-capture-status")
async def get_packet_capture_status():
    """Get packet capture status and statistics"""
    global packets_captured, packets_processed, traffic_stats
    
    with traffic_stats_lock:
        traffic_snapshot = dict(traffic_stats)
    
    interface, local_ip, netmask = get_local_network()
    
    return {
        "enabled": packet_capture_enabled,
        "running": packet_capture_running,
        "packets_captured": packets_captured,
        "packets_processed": packets_processed,
        "devices_with_traffic": len(traffic_snapshot),
        "local_ip": local_ip,
        "interface": interface,
        "limitation": "On switched networks, you can only see traffic to/from your monitoring machine, not traffic between other devices.",
        "traffic_stats": {ip: {
            "bytes_sent": stats["bytes_sent"],
            "bytes_recv": stats["bytes_recv"],
            "packets_sent": stats["packets_sent"],
            "packets_recv": stats["packets_recv"]
        } for ip, stats in list(traffic_snapshot.items())[:20]}  # Limit to first 20 for response size
    }

@app.get("/api/bandwidth")
async def get_bandwidth():
    """Get current bandwidth usage"""
    bandwidth_data = get_bandwidth_usage()
    return {"bandwidth": bandwidth_data}

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time updates"""
    await websocket.accept()
    active_connections.append(websocket)
    
    try:
        scan_counter = 0
        while True:
            # Do full scan every 15 iterations (30 seconds at 2 sec intervals)
            # This balances discovery with performance
            force_scan = (scan_counter % 15) == 0
            discovered = scan_network(force_full_scan=force_scan)
            scan_counter += 1
            
            # Update devices
            for device in discovered:
                device_key = device['ip']
                if device_key not in devices:
                    devices[device_key] = device
                else:
                    # Preserve bandwidth data when updating
                    existing_bandwidth = {
                        'upload_speed': devices[device_key].get('upload_speed'),
                        'download_speed': devices[device_key].get('download_speed'),
                        'total_bytes_sent': devices[device_key].get('total_bytes_sent'),
                        'total_bytes_recv': devices[device_key].get('total_bytes_recv'),
                    }
                    devices[device_key].update(device)
                    # Restore bandwidth if it existed
                    if existing_bandwidth['upload_speed'] is not None:
                        devices[device_key].update(existing_bandwidth)
            
            # Get bandwidth data
            bandwidth_data = get_bandwidth_usage()
            
            # Combine device and bandwidth data
            for device_key in devices:
                if device_key in bandwidth_data:
                    devices[device_key].update(bandwidth_data[device_key])
            
            # Send update to client
            await websocket.send_json({
                "type": "update",
                "devices": list(devices.values()),
                "timestamp": datetime.now().isoformat(),
                "scanning": scanning_in_progress
            })
            
            await asyncio.sleep(2)
    except WebSocketDisconnect:
        active_connections.remove(websocket)
    except Exception as e:
        print(f"WebSocket error: {e}")
        if websocket in active_connections:
            active_connections.remove(websocket)

# Serve static files - must be after API routes
frontend_dist = Path(__file__).parent.parent / "frontend" / "dist"

# Mount static files directory if it exists
static_files_dir = frontend_dist / "static"
if static_files_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_files_dir)), name="static")

# Serve assets directory if it exists
assets_dir = frontend_dist / "assets"
if assets_dir.exists():
    app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

# Serve frontend index.html for all other routes (must be last)
@app.get("/{full_path:path}")
async def serve_frontend(full_path: str):
    """Serve the frontend index.html for all routes"""
    # API and WebSocket routes are handled above, so this catches everything else
    index_file = frontend_dist / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"error": "Frontend not built. Please run 'npm run build' in the frontend directory."}, 404

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

