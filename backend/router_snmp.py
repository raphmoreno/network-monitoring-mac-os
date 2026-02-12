"""
Router SNMP Monitoring Module

This module provides SNMP-based bandwidth monitoring for routers that support SNMP.
This allows monitoring ALL device bandwidth, not just traffic to/from the monitoring machine.

Requirements:
    pip install pysnmp

Router Configuration:
    1. Enable SNMP on your router (usually in Advanced/Administration settings)
    2. Note the community string (usually "public" for read-only)
    3. Note your router's IP address (usually 192.168.1.1 or 192.168.0.1)

SNMP OIDs used:
    - Interface table: 1.3.6.1.2.1.2.2.1 (IF-MIB)
    - IP address table: 1.3.6.1.2.1.4.20.1 (IP-MIB)
    - ARP table: 1.3.6.1.2.1.4.22.1 (IP-MIB)
    - Interface stats: 1.3.6.1.2.1.2.2.1.10 (ifInOctets), 1.3.6.1.2.1.2.2.1.16 (ifOutOctets)
"""

try:
    from pysnmp.hlapi import *
    SNMP_AVAILABLE = True
except ImportError:
    SNMP_AVAILABLE = False
    print("pysnmp not available. Install with: pip install pysnmp")

import socket
import ipaddress
from typing import Dict, List, Optional, Tuple
from collections import defaultdict

class RouterSNMPMonitor:
    """Monitor router bandwidth using SNMP"""
    
    def __init__(self, router_ip: str, community: str = "public", port: int = 161):
        """
        Initialize SNMP monitor
        
        Args:
            router_ip: Router IP address (e.g., "192.168.1.1")
            community: SNMP community string (usually "public")
            port: SNMP port (usually 161)
        """
        if not SNMP_AVAILABLE:
            raise ImportError("pysnmp not available. Install with: pip install pysnmp")
        
        self.router_ip = router_ip
        self.community = community
        self.port = port
        self.interface_stats = {}  # Store previous stats for rate calculation
        self.device_bandwidth = {}  # Store bandwidth per device
        
    def get_router_ip(self) -> Optional[str]:
        """Get router IP (gateway) from routing table"""
        try:
            # Get default gateway
            import subprocess
            if socket.gethostname().startswith('darwin'):  # macOS
                result = subprocess.run(['route', '-n', 'get', 'default'], 
                                      capture_output=True, text=True)
                for line in result.stdout.split('\n'):
                    if 'gateway:' in line:
                        return line.split()[-1]
            else:  # Linux
                result = subprocess.run(['ip', 'route', 'show', 'default'], 
                                      capture_output=True, text=True)
                for line in result.stdout.split('\n'):
                    if 'default via' in line:
                        return line.split()[2]
        except Exception as e:
            print(f"Error getting router IP: {e}")
        return None
    
    def snmp_get(self, oid: str) -> Optional[int]:
        """Get a single SNMP value"""
        try:
            for (errorIndication, errorStatus, errorIndex, varBinds) in getCmd(
                SnmpEngine(),
                CommunityData(self.community),
                UdpTransportTarget((self.router_ip, self.port)),
                ContextData(),
                ObjectType(ObjectIdentity(oid)),
                lexicographicMode=False
            ):
                if errorIndication:
                    print(f"SNMP Error: {errorIndication}")
                    return None
                elif errorStatus:
                    print(f"SNMP Error: {errorStatus.prettyPrint()}")
                    return None
                else:
                    for varBind in varBinds:
                        return int(varBind[1])
        except Exception as e:
            print(f"SNMP get error: {e}")
            return None
        return None
    
    def snmp_walk(self, oid: str) -> List[Tuple[str, any]]:
        """Walk SNMP tree and return all values"""
        results = []
        try:
            for (errorIndication, errorStatus, errorIndex, varBinds) in nextCmd(
                SnmpEngine(),
                CommunityData(self.community),
                UdpTransportTarget((self.router_ip, self.port)),
                ContextData(),
                ObjectType(ObjectIdentity(oid)),
                lexicographicMode=False
            ):
                if errorIndication:
                    print(f"SNMP Walk Error: {errorIndication}")
                    break
                elif errorStatus:
                    print(f"SNMP Walk Error: {errorStatus.prettyPrint()}")
                    break
                else:
                    for varBind in varBinds:
                        oid_str = str(varBind[0])
                        value = varBind[1]
                        results.append((oid_str, value))
        except Exception as e:
            print(f"SNMP walk error: {e}")
        return results
    
    def get_interfaces(self) -> Dict[int, str]:
        """Get interface table from router"""
        interfaces = {}
        # IF-MIB::ifDescr - Interface descriptions
        oid = "1.3.6.1.2.1.2.2.1.2"
        results = self.snmp_walk(oid)
        
        for oid_str, value in results:
            # Extract interface index from OID
            if_index = int(oid_str.split('.')[-1])
            interface_name = str(value)
            interfaces[if_index] = interface_name
        
        return interfaces
    
    def get_interface_stats(self, if_index: int) -> Optional[Dict]:
        """Get interface statistics (bytes in/out)"""
        # IF-MIB::ifInOctets - Bytes received
        in_octets_oid = f"1.3.6.1.2.1.2.2.1.10.{if_index}"
        # IF-MIB::ifOutOctets - Bytes sent
        out_octets_oid = f"1.3.6.1.2.1.2.2.1.16.{if_index}"
        
        in_octets = self.snmp_get(in_octets_oid)
        out_octets = self.snmp_get(out_octets_oid)
        
        if in_octets is not None and out_octets is not None:
            return {
                "bytes_in": in_octets,
                "bytes_out": out_octets
            }
        return None
    
    def get_arp_table(self) -> Dict[str, str]:
        """Get ARP table from router (IP to MAC mapping)"""
        arp_table = {}
        # IP-MIB::ipNetToMediaPhysAddress - ARP table
        oid = "1.3.6.1.2.1.4.22.1.2"
        results = self.snmp_walk(oid)
        
        # Also need IP addresses
        ip_oid = "1.3.6.1.2.1.4.22.1.3"
        ip_results = self.snmp_walk(ip_oid)
        
        # Map interface index to IP
        ip_map = {}
        for oid_str, value in ip_results:
            parts = oid_str.split('.')
            if_index = int(parts[-2])
            ip = '.'.join(parts[-4:])
            ip_map[if_index] = ip
        
        # Map MAC to IP
        for oid_str, value in results:
            parts = oid_str.split('.')
            if_index = int(parts[-1])
            mac = ':'.join([f"{int(b):02x}" for b in value])
            if if_index in ip_map:
                ip = ip_map[if_index]
                arp_table[ip] = mac
        
        return arp_table
    
    def get_bandwidth_per_device(self) -> Dict[str, Dict]:
        """
        Get bandwidth per device from router
        
        Note: This is a simplified implementation. 
        Full implementation requires mapping devices to router interfaces,
        which varies by router model and configuration.
        """
        bandwidth_data = {}
        
        # Get interfaces
        interfaces = self.get_interfaces()
        
        # For each interface, get statistics
        for if_index, if_name in interfaces.items():
            # Skip loopback and non-ethernet interfaces
            if 'lo' in if_name.lower() or 'tun' in if_name.lower():
                continue
            
            stats = self.get_interface_stats(if_index)
            if stats:
                # Calculate bandwidth if we have previous stats
                if if_index in self.interface_stats:
                    old_stats = self.interface_stats[if_index]
                    # Calculate rate (simplified - would need timestamps for accurate rates)
                    bytes_in = stats["bytes_in"]
                    bytes_out = stats["bytes_out"]
                    
                    # Store for next calculation
                    self.interface_stats[if_index] = stats
                    
                    # Map to device (this is simplified - real implementation needs device mapping)
                    # For now, we'll use interface name as device identifier
                    bandwidth_data[if_name] = {
                        "bytes_in": bytes_in,
                        "bytes_out": bytes_out,
                        "interface": if_name
                    }
                else:
                    # First time, just store stats
                    self.interface_stats[if_index] = stats
        
        return bandwidth_data
    
    def test_connection(self) -> bool:
        """Test SNMP connection to router"""
        try:
            # Try to get system description
            oid = "1.3.6.1.2.1.1.1.0"  # sysDescr
            result = self.snmp_get(oid)
            if result is not None:
                print(f"✅ SNMP connection successful to {self.router_ip}")
                return True
            else:
                print(f"❌ SNMP connection failed to {self.router_ip}")
                return False
        except Exception as e:
            print(f"❌ SNMP test error: {e}")
            return False


def get_router_monitor(router_ip: Optional[str] = None, community: str = "public") -> Optional[RouterSNMPMonitor]:
    """
    Create and test router SNMP monitor
    
    Args:
        router_ip: Router IP address (if None, will try to auto-detect)
        community: SNMP community string
    
    Returns:
        RouterSNMPMonitor instance if successful, None otherwise
    """
    if not SNMP_AVAILABLE:
        print("⚠️  pysnmp not available. Install with: pip install pysnmp")
        return None
    
    monitor = RouterSNMPMonitor(router_ip or "192.168.1.1", community)
    
    # Auto-detect router IP if not provided
    if not router_ip:
        detected_ip = monitor.get_router_ip()
        if detected_ip:
            monitor.router_ip = detected_ip
            print(f"🔍 Detected router IP: {detected_ip}")
    
    # Test connection
    if monitor.test_connection():
        return monitor
    else:
        print("❌ Could not connect to router via SNMP")
        print("   Make sure SNMP is enabled on your router")
        print("   Check router IP and community string")
        return None


# Example usage
if __name__ == "__main__":
    # Try to connect to router
    monitor = get_router_monitor()
    
    if monitor:
        # Get interfaces
        print("\n📡 Router Interfaces:")
        interfaces = monitor.get_interfaces()
        for if_index, if_name in interfaces.items():
            print(f"  {if_index}: {if_name}")
        
        # Get bandwidth data
        print("\n📊 Interface Bandwidth:")
        bandwidth = monitor.get_bandwidth_per_device()
        for device, stats in bandwidth.items():
            print(f"  {device}: {stats['bytes_in']} bytes in, {stats['bytes_out']} bytes out")

