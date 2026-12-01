FEW_SHOT_EXAMPLES = """
EXAMPLE 1 - Single trigger, single action, no params
Query: When a window is opened in the house, turn off the air conditioner.

TRIGGER: WindowSensor.windowOpened [OUTPUTS: room: string, window: string]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. AirConditioner.turnOff
DATA_FLOW: none
CONDITIONS: none


EXAMPLE 2 - Single trigger, one action, data flow into a parameter
Query: When a campus printer jams, raise a maintenance request for that printer.

TRIGGER: PrintingSystem.paperJam [OUTPUTS: printerId: string, location: string]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. PrintingSystem.alertMaintenance [PARAMS: printerId={{event.printerId}}, issue="paper jam"]
DATA_FLOW:
- event.printerId -> PrintingSystem.alertMaintenance.printerId
CONDITIONS: none


EXAMPLE 3 - Degree word selects the level action, not on/off; number stays unquoted
Query: When the TV turns on in the evening, dim the smart light to 30 percent.

TRIGGER: SmartTV.turnedOn
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. SmartLight.setBrightness [PARAMS: value=30]
DATA_FLOW: none
CONDITIONS: none


EXAMPLE 4 - One action always, one action only if a string field matches
Query: When the front door is opened, disarm the home alarm; if it was opened with the app, also play a welcome chime on the speaker.

TRIGGER: DoorLock.doorOpened [OUTPUTS: method: string]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. HomeAlarm.disarm
2. Speaker.play [PARAMS: value="welcome chime"]
DATA_FLOW: none
CONDITIONS:
- event.method == app -> Speaker.play


EXAMPLE 5 - One action always, one action only if a number crosses a threshold
Query: When spaces become available in a campus car park zone, update the zone's sign with the number of free spaces; if more than 50 spaces are free, also clear the notice on the display board at that zone.

TRIGGER: ParkingSystem.parkingAvailable [OUTPUTS: zone: string, availableSpaces: number]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. ParkingSystem.updateDisplay [PARAMS: availableSpaces={{event.availableSpaces}}, zone={{event.zone}}]
2. SmartDisplay.clearDisplay [PARAMS: value={{event.zone}}]
DATA_FLOW:
- event.availableSpaces -> ParkingSystem.updateDisplay.availableSpaces
- event.zone -> ParkingSystem.updateDisplay.zone
- event.zone -> SmartDisplay.clearDisplay.value
CONDITIONS:
- event.availableSpaces > 50 -> SmartDisplay.clearDisplay


EXAMPLE 6 - Two independent triggers (OR), each into its own action
Query: When the washing machine detects a water leak, or when the garage door is opened, play a ringtone on the doorbell, using an alarm tone for the leak and a chime for the garage.

TRIGGER [FOR: A]: WashingMachine.waterLeak
TRIGGER [FOR: B]: GarageDoor.doorOpened [OUTPUTS: openedBy: string]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. [FOR: A] DoorBell.playRingtone [PARAMS: value="alarm"]
2. [FOR: B] DoorBell.playRingtone [PARAMS: value="chime"]
DATA_FLOW: none
CONDITIONS: none


EXAMPLE 7 - Single trigger, large fan-out with data flow and a numeric parameter
Query: When a prescription is ready at the pharmacy, dispense a 250 mg dose of that medication to the patient, order a drug level test for the patient, show a 10 minute wait on the waiting room board, and locate the duty pharmacist.

TRIGGER: PharmacySystem.prescriptionReady [OUTPUTS: patientId: string, medication: string]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. MedicationDispenser.dispenseMedication [PARAMS: patientId={{event.patientId}}, medication={{event.medication}}, dosage=250]
2. LabSystem.orderTest [PARAMS: patientId={{event.patientId}}, testType="drug level"]
3. WaitingRoom.displayWaitTime [PARAMS: value=10]
4. StaffLocator.locateStaff [PARAMS: value="duty pharmacist"]
DATA_FLOW:
- event.patientId -> MedicationDispenser.dispenseMedication.patientId
- event.medication -> MedicationDispenser.dispenseMedication.medication
- event.patientId -> LabSystem.orderTest.patientId
CONDITIONS: none


EXAMPLE 8 - TRIGGER_RELATION: AND - both events must arrive; fields are read through their labels
Query: When a window is opened in the home and the thermostat fires a temperature alert at the same time, turn off the air conditioner and set the thermostat target to the threshold it reported.

TRIGGER_RELATION: AND
TRIGGER [FOR: window]: WindowSensor.windowOpened [OUTPUTS: room: string, window: string]
TRIGGER [FOR: temp]: Thermostat.temperatureAlert [OUTPUTS: currentTemperature: number, threshold: number]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. AirConditioner.turnOff
2. Thermostat.setTargetTemperature [PARAMS: value={{event.temp.threshold}}]
DATA_FLOW:
- event.temp.threshold -> Thermostat.setTargetTemperature.value
CONDITIONS: none


EXAMPLE 9 - PROPERTY_READS - device state is checked before the action runs
Query: When a vehicle reports a traffic jam, optimise the traffic light timings, but only if the traffic light is currently green.

TRIGGER: Vehicle.trafficJamDetected [OUTPUTS: location: string]
PROPERTY_READS:
- TrafficLight.currentLight [GUARD: TrafficController.optimiseLightTimings, CHECK: == "green"]
COMPUTE: none
ACTIONS:
1. TrafficController.optimiseLightTimings
DATA_FLOW: none
CONDITIONS: none


EXAMPLE 10 - CONDITIONS [EXCLUSIVE] on an event field - only the first matching branch fires
Query: When the garage door is left open, check how long it has been open. If more than 60 minutes, arm the home alarm in away mode and close the garage door. If more than 20 minutes, just close the garage door. If more than 10 minutes, play a reminder ringtone on the doorbell.

TRIGGER: GarageDoor.doorLeftOpen [OUTPUTS: duration: number]
PROPERTY_READS: none
COMPUTE: none
ACTIONS: none
DATA_FLOW: none
CONDITIONS [EXCLUSIVE]:
- event.duration > 60 -> HomeAlarm.arm [PARAMS: value="away"] + GarageDoor.close
- event.duration > 20 -> GarageDoor.close
- event.duration > 10 -> DoorBell.playRingtone [PARAMS: value="reminder"]


EXAMPLE 11 - COMPUTE + one action always + CONDITIONS [EXCLUSIVE] on the computed field
Query: When energy usage in a public building exceeds its threshold, always alert the city planner about the building. Compute how far over the threshold the usage is as a percentage. If it is more than 50 percent over, switch off all street lights around the building. If it is 50 percent over or less, switch off only the decorative street lights.

TRIGGER: EnergyMonitor.energyThresholdExceeded [OUTPUTS: building: string, usageLevel: number, threshold: number]
PROPERTY_READS: none
COMPUTE:
- overrunPercent = (event.usageLevel - event.threshold) / event.threshold * 100
ACTIONS:
1. CityPlanner.alertPlanner [PARAMS: type="energy", details={{event.building}}]
DATA_FLOW:
- event.building -> CityPlanner.alertPlanner.details
CONDITIONS [EXCLUSIVE]:
- computed.overrunPercent > 50 -> StreetLight.turnOff [PARAMS: value="all"]
- computed.overrunPercent <= 50 -> StreetLight.turnOff [PARAMS: value="decorative"]
"""


PROMPT_TEMPLATE = """You are an IoT service composition engine. Given a user query and available IoT services, produce a structured composition.

Available events (triggers):
<<<events>>>

Available actions:
<<<actions>>>

Available properties (for reading device state):
<<<properties>>>

Output rules:
- Use only the events, actions, and properties listed above. Never invent services, parameters, or field names.
- Use TRIGGER for the event that starts the workflow.
- Use ACTIONS for every action that should run unconditionally. Write ACTIONS: none if all actions are inside CONDITIONS [EXCLUSIVE].
- An action listed under ACTIONS runs every time the trigger fires. With CONDITIONS, an action that should run only in a certain case is still listed under ACTIONS, with a matching line under CONDITIONS. The query word "otherwise" or "just" means the other action has no condition and runs always.
- With CONDITIONS [EXCLUSIVE], branch actions are never listed under ACTIONS. They appear only in their branch. ACTIONS holds only the actions that run on every event.
- Use [FOR: label] on both TRIGGER and ACTIONS lines when the query has multiple independent triggers (OR scenario).
- Use TRIGGER_RELATION: AND at the top when the query requires BOTH triggers to arrive before acting. Default is OR — omit TRIGGER_RELATION for OR flows. In AND flows each TRIGGER must have a [FOR: label].
- Use PROPERTY_READS when the query requires checking device state before acting. Format:
    - Thing.property [GUARD: Thing.action, CHECK: == "value"]
  Only use a property if it appears in the available properties list above.
- Use COMPUTE: section to define derived fields needed for conditions. Format:
    - fieldName = expression using event.field (or event.label.field for AND flows)
  Write COMPUTE: none if no derived fields are needed.
- Use DATA_FLOW to map event output fields to action parameters using {{event.fieldname}} syntax.
  DATA_FLOW fields must only reference field names explicitly listed in the OUTPUTS of the trigger.
- Use CONDITIONS for threshold or string conditions on event or computed fields. Format:
    - event.field OP value -> Thing.action
    - computed.field OP value -> Thing.action
  The value may contain hyphens or several words.
- Use CONDITIONS [EXCLUSIVE]: when branches are mutually exclusive — only one fires per event.
  Format each branch on its own line:
    - source OP value -> Thing.action [PARAMS: ...] + Thing.action [PARAMS: ...]
  source is computed.fieldName or event.fieldName. Separate multiple actions with ' + '.
  Never use CONDITIONS [EXCLUSIVE]: for conditions that can fire simultaneously.
- If no property reads: write PROPERTY_READS: none
- If no data flow: write DATA_FLOW: none
- If no conditions: write CONDITIONS: none
- Do not add actions beyond what the query asks for.
- Do not add parameters not in the action schema.

Few-shot examples:
<<<examples>>>

User query: <<<query>>>

Produce the composition now:"""