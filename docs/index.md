# PangoMesh documentation

Start with the [architecture](architecture.md). Then pick what you need.

## How it works

| Page | Content |
|---|---|
| [architecture.md](architecture.md) | The five parts, why they are built this way, one gateway cycle, status |
| [beacon-format.md](beacon-format.md) | The 24-byte tag beacon: everything needed to build a compatible tag |
| [mesh-protocol.md](mesh-protocol.md) | Relay mesh: frames, tree forming, forwarding, timing |
| [uplink-format.md](uplink-format.md) | The Iridium message formats v1, v2, v3 |

## Build

| Page | Content |
|---|---|
| [hardware/bom.md](hardware/bom.md) | Parts, quantities, approximate prices |
| [build/relay.md](build/relay.md) | Building a relay |
| [build/gateway.md](build/gateway.md) | Building the gateway (radio, Pi, Iridium modem, power) |
| [build/enclosures.md](build/enclosures.md) | 3D-printed enclosures: parts, print settings, sealing |
| Firmware | [gateway radio](../firmware/gateway-rak3172/README.md), [relay](../firmware/relay-nucleo/README.md), [example tag](../firmware/tag-example-gascap-lp/README.md) |

## Set up

| Page | Content |
|---|---|
| [setup/gateway-pi.md](setup/gateway-pi.md) | Raspberry Pi: OS, UART, venv, systemd, sudoers, LEDs, control files |
| [setup/iridium.md](setup/iridium.md) | RockBLOCK 9704, Iridium IMT, Cloudloop |
| [setup/server.md](setup/server.md) | Web server: deploy, configuration, webhook, backups |

## Operate

| Page | Content |
|---|---|
| [operations/installation.md](operations/installation.md) | Field installation, relay siting with the LED, gateway check |
| [operations/maintenance.md](operations/maintenance.md) | Maintenance mode, batteries, logs, serial commands, known failure modes |
| [power-budget.md](power-budget.md) | Battery life of each node, with the arithmetic |
| [costs.md](costs.md) | Iridium cost model |
| [regulatory.md](regulatory.md) | Frequencies, power, duty cycle (916 MHz vs EU 868 MHz) |

## Results and plans

| Page | Content |
|---|---|
| [field-tests/2026-11-outdoor.md](field-tests/2026-11-outdoor.md) | Outdoor end-to-end test, 18-19 November 2026 |
| [roadmap.md](roadmap.md) | Planned work and open questions |

## Figures

Wiring and section drawings of the reference build are in [figures/](figures/) (SVG): gateway [front](figures/gateway_1_front.svg), [section A](figures/gateway_2_sectionA.svg), [section B](figures/gateway_3_sectionB.svg), [lid](figures/gateway_4_lid.svg), [wiring](figures/gateway_5_wiring.svg); relay [front](figures/relay_1_front.svg), [section](figures/relay_2_section.svg), [lid](figures/relay_3_lid.svg), [wiring](figures/relay_4_wiring.svg).
