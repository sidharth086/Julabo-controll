import serial
import time
import argparse # New module for command-line arguments

# --- Communication Parameters (MUST MATCH Presto Settings) ---
COM_PORT = 'COM3'  
BAUD_RATE = 4800   
PARITY_SETTING = serial.PARITY_EVEN # CRITICAL: Even Parity (Per manual)
DATA_BITS = serial.SEVENBITS         # FIX: Changed to SEVENBITS (Per manual)

# --- Operational Settings ---
TARGET_TEMP = 23.0   # Default target temperature (°C)
MONITOR_TIME = 300   # Seconds to monitor actual temperature (5 minutes)
POLL_INTERVAL = 2    # How often to read the temperature (seconds)
COMMAND_TERMINATOR = '\r' # Confirmed working: Carriage Return (\r)
DEVICE_ADDRESS = ''      # Confirmed working: No device address prefix needed

# --- Presto LH40 Commands (MATCHING MANUAL) ---
CMD_SET_TEMP = "out_sp_00" # Set working temperature
CMD_GET_TEMP = "in_pv_00"  # Read actual bath temperature
CMD_START = "out_mode_05 1"        # Start circulating
CMD_STOP = "out_mode_05 0"          # Stop circulating
CMD_VERSION = "version"    # Get device ID

def execute_control(action, target_temp):
    """
    Connects to the Julabo Presto LH40, performs the specified action (start/stop),
    and monitors the temperature if the action is 'start' or 'monitor'.
    """
    ser = None
    
    # Flag to prevent double-stopping in the finally block if the action was already 'stop'
    is_stopped_explicitly = False

    # 1. Establish Connection
    print(f"Connecting to Presto LH40 on {COM_PORT} at {BAUD_RATE} Baud...")
    try:
        ser = serial.Serial(
            port=COM_PORT,
            baudrate=BAUD_RATE,
            parity=PARITY_SETTING,
            stopbits=serial.STOPBITS_ONE,
            bytesize=DATA_BITS,
            rtscts=False,     
            xonxoff=False,    
            timeout=3         
        )
        time.sleep(0.1) 
        print("✅ Connection established. Sending initial commands...")
        print(f"⚠️ COMMAND CHECK: Ensure Presto is set to REMOTE/PC control mode.")
        
        # 2. Get Identification (Robust test command) 
        version_cmd = f'{DEVICE_ADDRESS}{CMD_VERSION}{COMMAND_TERMINATOR}'
        ser.write(version_cmd.encode('ascii'))
        time.sleep(0.5)
        # Read all available bytes to clear buffer and ensure full response
        response = ser.read_all().decode('ascii').strip().replace('\x00', '')
        
        print(f"🎉 Device Identification: {response if response else 'No Response (Check cable/mode)'}")


        # --- Action Logic ---
        if action == 'stop':
            # Send STOP command immediately
            ser.write(f"{DEVICE_ADDRESS}{CMD_STOP}{COMMAND_TERMINATOR}".encode('ascii'))
            time.sleep(0.5)
            print("\n⏹️ Circulator STOP command sent. Disconnecting.")
            is_stopped_explicitly = True
            return # Exit after sending stop command

        if action == 'start' or action == 'monitor':
            
            # 3. Set the Setpoint (out_sp_00 35.00)
            set_cmd = f"{DEVICE_ADDRESS}{CMD_SET_TEMP} {target_temp:.2f}{COMMAND_TERMINATOR}"
            ser.write(set_cmd.encode('ascii'))
            time.sleep(0.5)
            print(f"🌡️ Sent Setpoint: {target_temp:.2f}°C (Command: {set_cmd.strip()})")
            
            # 4. Start the Circulator (start)
            start_cmd = f"{DEVICE_ADDRESS}{CMD_START}{COMMAND_TERMINATOR}"
            ser.write(start_cmd.encode('ascii'))
            time.sleep(1)
            print("▶️ Circulator Started (start command)")

            # Only monitor if the action explicitly demands it
            if action == 'monitor':
                
                # 5. Monitor the Actual Temperature
                print("\n--- Monitoring Actual Temperature ---")
                
                end_time = time.time() + MONITOR_TIME
                while time.time() < end_time:
                    # Send the Get Temperature Command (in_pv_00)
                    get_cmd = f"{DEVICE_ADDRESS}{CMD_GET_TEMP}{COMMAND_TERMINATOR}"
                    ser.write(get_cmd.encode('ascii'))
                    
                    # Read the response 
                    time.sleep(0.1)
                    response = ser.read_until(b'\r').decode('ascii').strip().replace('\x00', '')
                    
                    # Attempt to clean and convert the response string to a float
                    try:
                        actual_temp = float(response)
                        status = "HEATING" if actual_temp < target_temp else "STABLE"
                        print(f"[{time.strftime('%H:%M:%S')}] Actual Temp: **{actual_temp:.2f}°C** | Status: {status}")
                        
                    except ValueError:
                        print(f"[{time.strftime('%H:%M:%S')}] Failed to parse temp: Received '{response}'")

                    time.sleep(POLL_INTERVAL)
            
            # If start was requested, but monitoring wasn't, the script exits here.
            
    except serial.SerialException as e:
        print(f"\n❌ SERIAL ERROR: Could not open port or communicate.")
        print(f"   Details: {e}")
        print("   Ensure: 1. COM port is correct. 2. No other program is using the port.")
        
    except Exception as e:
        print(f"\n❌ An unexpected error occurred: {e}")
        
    finally:
        # 6. Ensure the Circulator is Stopped and Port is Closed
        if ser and ser.is_open:
            if not is_stopped_explicitly:
                try:
                    # Send the STOP command before disconnecting
                    ser.write(f"{DEVICE_ADDRESS}{CMD_STOP}{COMMAND_TERMINATOR}".encode('ascii'))
                    time.sleep(0.5)
                    print("\n⏹️ Circulator Stopped (stop command).")
                except Exception as e:
                    print(f"Warning: Failed to send STOP command during cleanup: {e}")
            
            ser.close()
            print("Port closed.")


# --- EXECUTE THE MAIN FUNCTION ---
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Control Julabo Presto LH40 via serial connection.")
    
    # Mutually exclusive group for main actions (start/stop)
    action_group = parser.add_mutually_exclusive_group()
    action_group.add_argument('--start', action='store_true', 
                              help='Set temperature, start circulator, and begin monitoring loop.')
    action_group.add_argument('--stop', action='store_true', 
                              help='Stop the circulator and exit immediately.')

    parser.add_argument('--temp', type=float, default=TARGET_TEMP, 
                        help=f'Target temperature in °C (used with --start). Default: {TARGET_TEMP} °C.')
    
    args = parser.parse_args()

    # Determine the action
    action = 'monitor' # Default behavior if no argument is passed (original behavior)
    if args.stop:
        action = 'stop'
    elif args.start:
        action = 'start'
        # If --start is used, we also run the monitoring loop
        action = 'monitor'
        
    # Execute the control function
    execute_control(action, args.temp)