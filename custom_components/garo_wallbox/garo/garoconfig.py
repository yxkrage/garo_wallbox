from . import const, utils, GaroCharger

class GaroConfig:

    def __init__(self, json):
        self.max_charge_current = utils.read_value(json,'maxChargeCurrent', 0)
        self.product_id = int(utils.read_value(json, 'productId', '0'))
        self.product = const.PRODUCT_MAP[self.product_id] if self.product_id in const.PRODUCT_MAP else const.GaroProductInfo('Unknown')
        self.serial_number = utils.read_value(json,'serialNumber', 0)
        self.firmware_version = utils.read_value(json, 'firmwareVersion', 0)
        self.firmware_revision = utils.read_value(json, 'firmwareRevision', 0)
        self.factory_charge_limit = utils.read_value(json, 'factoryChargeLimit', 0)
        self.charge_limit_enabled = utils.read_bool(json, 'reducedIntervalsEnabled')
        self.switch_charge_limit = utils.read_value(json,'switchChargeLimit', 0)
        self.software_version = utils.read_value(json,'softwareVersion', 0)
        self.package_version = utils.read_value(json, 'packageVersion', '0')
        self.twin_serial = utils.read_value(json, 'twinSerial', 0)
        self.standalone = utils.read_bool(json, 'standalone')
        self.local_load_balanced = utils.read_bool(json, 'localLoadBalanced')
        self.group_load_balanced = utils.read_bool(json, 'groupLoadBalanced')
        self.group_load_balanced101 = utils.read_bool(json, 'groupLoadBalanced101')
        self.reduced_current_intervals = utils.read_value(json, 'reducedCurrentIntervals', [])
        if not isinstance(self.reduced_current_intervals, list) or not all(
            isinstance(period, dict)
            and all(key in period for key in ('schemaId', 'start', 'stop', 'weekday', 'chargeLimit'))
            for period in self.reduced_current_intervals
        ):
            raise ValueError("Invalid reduced-current periods")
        self.warning_temperature = json.get('warningTemperature')
        self.cutoff_temperature = json.get('cutoffTemperature')


        slaves = utils.read_value(json, 'slaveList', [])
        self._master_charger: GaroCharger | None = None
        self._twin_charger: GaroCharger | None = None
        self._slaves: list[GaroCharger] = []
        for charger in [GaroCharger(slave) for slave in slaves]:
            if charger.serial_number == self.serial_number:
                self._master_charger = charger
                continue
            if charger.serial_number == self.twin_serial:
                self._twin_charger = charger
                continue
            self._slaves.append(charger)
        if self._master_charger is None:
            raise ValueError("Wallbox configuration is missing its master outlet")
        
    @property
    def master_charger(self) -> GaroCharger:
        if self._master_charger is None:
            raise ValueError("Master outlet is not initialized")
        return self._master_charger
    
    @property
    def twin_charger(self) -> GaroCharger | None:
        return self._twin_charger
    
    @property
    def slaves(self) -> list[GaroCharger]:
        return self._slaves

    @property
    def has_twin(self):
        return self.twin_serial > 0
    
    @property
    def has_slaves(self):
        return len(self._slaves) > 0
    
    @property
    def has_outlet(self):
        return self.product.has_outlet and (self.firmware_version > 7 or (self.firmware_version == 7 and self.firmware_revision >= 5))
    
    @property
    def has_load_balancer(self):
        return self.local_load_balanced or self.group_load_balanced or self.group_load_balanced101
