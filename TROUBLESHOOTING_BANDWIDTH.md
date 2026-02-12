# Troubleshooting Bandwidth Monitoring

## Why don't I see bandwidth for other devices?

### The Problem: Switched Networks

Most modern networks use **switches** (not hubs). Switches are intelligent devices that only forward network packets to the specific port where the destination device is connected. This means:

- ✅ You CAN see: Traffic to/from your monitoring machine
- ✅ You CAN see: Broadcast traffic (sent to all devices)
- ✅ You CAN see: Multicast traffic
- ❌ You CANNOT see: Traffic between two other devices (e.g., phone ↔ router, TV ↔ server)

### Why This Happens

When Device A sends data to Device B on a switched network:
1. The switch receives the packet on Device A's port
2. The switch looks up Device B's MAC address in its table
3. The switch forwards the packet ONLY to Device B's port
4. Your monitoring machine (Device C) never sees this packet

Even with promiscuous mode enabled, your network interface card (NIC) can only see packets that the switch forwards to your port.

### Solutions

#### Option 1: Monitor at the Router/Gateway
- Configure your router to log traffic or provide SNMP data
- Many routers have built-in bandwidth monitoring
- Some routers support port mirroring/SPAN

#### Option 2: Port Mirroring/SPAN (if your switch supports it)
- Configure your switch to mirror all traffic to your monitoring port
- This requires managed switch configuration
- Not available on most consumer-grade routers/switches

#### Option 3: Network Tap
- Install a network tap device between your router and switch
- A tap copies all traffic to a monitoring port
- Requires hardware purchase and network reconfiguration

#### Option 4: Router/AP Firmware with Monitoring
- Use router firmware like DD-WRT, OpenWrt, or pfSense
- These often have built-in bandwidth monitoring per device
- Access router APIs or SNMP to get per-device statistics

### What You CAN Monitor

Even with the limitation, you can still monitor:

1. **Your machine's traffic**: Full upload/download (this works perfectly)
2. **Traffic to/from your machine**: When other devices communicate with your monitoring machine
3. **Device activity**: You can see when devices are active (sending/receiving to your machine)
4. **Network discovery**: All devices on the network are discovered and displayed

### Testing Packet Capture

1. Check if packets are being captured:
   ```bash
   curl http://localhost:8000/api/packet-capture-status
   ```
   
2. Look for:
   - `packets_captured`: Should increase over time
   - `packets_processed`: Should match captured packets (for IP packets)
   - `devices_with_traffic`: Devices that have communicated with your machine

3. Generate test traffic:
   - Ping other devices from your monitoring machine
   - Access a device from your monitoring machine (e.g., SSH, HTTP)
   - You should see bandwidth data for that device

### Expected Behavior

- ✅ Your laptop: Full bandwidth monitoring (upload/download)
- ⚠️ Other devices: Only shows bandwidth when they communicate WITH your monitoring machine
- ⚠️ Inter-device traffic: Not visible (this is normal on switched networks)

### Alternative: Router-Based Monitoring

For complete network visibility, consider:
- Using your router's web interface (many routers show per-device bandwidth)
- Installing monitoring software on your router (if it supports custom firmware)
- Using network monitoring appliances (e.g., pfSense, OPNsense)

