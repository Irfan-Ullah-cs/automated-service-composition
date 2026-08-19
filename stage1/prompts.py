FEW_SHOT_EXAMPLES = """
EXAMPLE 1 — Single trigger, single action, no params
Query: When a window is opened in the house, turn off the air conditioner.

TRIGGER: WindowSensor.windowOpened [OUTPUTS: room: string, window: string]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. AirConditioner.turnOff
DATA_FLOW: none
CONDITIONS: none


EXAMPLE 2 — Single trigger, one action, data flow into a parameter
Query: When a campus printer jams, raise a maintenance request for that printer.

TRIGGER: PrintingSystem.paperJam [OUTPUTS: printerId: string, location: string]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. PrintingSystem.alertMaintenance [PARAMS: printerId={{event.printerId}}, issue="paper jam"]
DATA_FLOW:
- event.printerId -> PrintingSystem.alertMaintenance.printerId
CONDITIONS: none


EXAMPLE 3 — Single trigger, two actions, one with a data flow
Query: When a vehicle detects a traffic jam, optimise the traffic light timings and send a route update to other vehicles.

TRIGGER: Vehicle.trafficJamDetected [OUTPUTS: location: string]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. TrafficController.optimiseLightTimings
2. Vehicle.notifyVehicle [PARAMS: type="traffic jam", details={{event.location}}]
DATA_FLOW:
- event.location -> Vehicle.notifyVehicle.details
CONDITIONS: none


EXAMPLE 4 — Degree word selects the level action, not on/off; number stays unquoted
Query: When the TV turns on in the evening, dim the smart light to 30 percent.

TRIGGER: SmartTV.turnedOn
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. SmartLight.setBrightness [PARAMS: value=30]
DATA_FLOW: none
CONDITIONS: none


EXAMPLE 5 — One action always, one action only if a string field matches
Query: When an air quality sensor reports pollution, show a warning on the display board; if the pollutant is CO2, also raise the building ventilation.

TRIGGER: AirQualitySensor.pollutionAlert [OUTPUTS: level: number, location: string, pollutant: string]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. SmartDisplay.showAnnouncement [PARAMS: message="Air quality warning", location={{event.location}}]
2. HVAC.setVentilation [PARAMS: building={{event.location}}, level="high"]
DATA_FLOW:
- event.location -> SmartDisplay.showAnnouncement.location
- event.location -> HVAC.setVentilation.building
CONDITIONS:
- event.pollutant == CO2 -> HVAC.setVentilation


EXAMPLE 6 — One action always, one action only if a number crosses a threshold
Query: When a patient monitor reports a blood pressure alert, alert the nurse; if the systolic reading is 180 or above, also page the doctor.

TRIGGER: PatientMonitor.bloodPressureAlert [OUTPUTS: patientId: string, systolic: number, diastolic: number]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. NurseStation.alertNurse [PARAMS: type="blood pressure", patientId={{event.patientId}}, ward="cardiology"]
2. DoctorPager.pageDoctor [PARAMS: urgency="urgent", location="cardiology", message="High blood pressure"]
DATA_FLOW:
- event.patientId -> NurseStation.alertNurse.patientId
CONDITIONS:
- event.systolic >= 180 -> DoctorPager.pageDoctor


EXAMPLE 7 — Two independent triggers (OR), each into its own action
Query: When a window is left open, or when the garage door is left open, announce a reminder through the speaker.

TRIGGER [FOR: A]: WindowSensor.windowOpened [OUTPUTS: room: string, window: string]
TRIGGER [FOR: B]: GarageDoor.doorLeftOpen [OUTPUTS: duration: number]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. [FOR: A] Speaker.announce [PARAMS: value="A window has been left open"]
2. [FOR: B] Speaker.announce [PARAMS: value="The garage door has been left open"]
DATA_FLOW: none
CONDITIONS: none


EXAMPLE 8 — Single trigger, large fan-out with data flow and a numeric parameter
Query: When a lab result is ready, alert the nurse, page the doctor, schedule a follow-up MRI for the patient, and update the waiting room board.

TRIGGER: LabSystem.resultsReady [OUTPUTS: patientId: string, testType: string]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. NurseStation.alertNurse [PARAMS: type="lab result", patientId={{event.patientId}}, ward="general"]
2. DoctorPager.pageDoctor [PARAMS: urgency="routine", location="general ward", message={{event.testType}}]
3. MRIScanner.scheduleScan [PARAMS: patientId={{event.patientId}}, scanType="follow-up", urgency="routine"]
4. WaitingRoom.displayWaitTime [PARAMS: value=15]
DATA_FLOW:
- event.patientId -> NurseStation.alertNurse.patientId
- event.testType -> DoctorPager.pageDoctor.message
- event.patientId -> MRIScanner.scheduleScan.patientId
CONDITIONS: none


EXAMPLE 9 — TRIGGER_RELATION: AND — both events must arrive before acting
Query: When a window is opened in the home and the thermostat fires a temperature alert at the same time, turn off the air conditioner and set the thermostat to auto mode.

TRIGGER_RELATION: AND
TRIGGER [FOR: window]: WindowSensor.windowOpened [OUTPUTS: room: string, window: string]
TRIGGER [FOR: temp]: Thermostat.temperatureAlert [OUTPUTS: currentTemperature: number, threshold: number]
PROPERTY_READS: none
COMPUTE: none
ACTIONS:
1. AirConditioner.turnOff
2. Thermostat.setMode [PARAMS: value="auto"]
DATA_FLOW: none
CONDITIONS: none


EXAMPLE 10 — COMPUTE + CONDITIONS [EXCLUSIVE] — derived field drives 3-way exclusive branch
Query: When abnormally high water flow is detected in a campus building, always show a water flow warning on the display board. Compute a severity level from the flow rate. If above 100 litres per minute, also alert security and show a flood warning. If above 50, alert security only. Otherwise show a low-priority notice on the board.

TRIGGER: WaterSensor.highFlowDetected [OUTPUTS: location: string, flowRate: number]
PROPERTY_READS: none
COMPUTE:
- flowSeverity = event.flowRate > 100 ? "critical" : event.flowRate > 50 ? "high" : "low"
ACTIONS:
1. SmartDisplay.showAnnouncement [PARAMS: message="Water flow alert detected", location={{event.location}}]
DATA_FLOW:
- event.location -> SmartDisplay.showAnnouncement.location
CONDITIONS [EXCLUSIVE]:
- computed.flowSeverity == critical -> SecuritySystem.alertSecurity [PARAMS: type="flood", location={{event.location}}] + SmartDisplay.showAnnouncement [PARAMS: message="Flood warning: critical water flow detected", location={{event.location}}]
- computed.flowSeverity == high -> SecuritySystem.alertSecurity [PARAMS: type="high water flow", location={{event.location}}]
- computed.flowSeverity == low -> SmartDisplay.showAnnouncement [PARAMS: message="Low-priority water flow notice", location={{event.location}}]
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
- An action listed under ACTIONS runs every time the trigger fires. If an action should run only in a certain case, still list it under ACTIONS and add a matching line under CONDITIONS. The query word "otherwise" or "just" means the other action has no condition and runs always.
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