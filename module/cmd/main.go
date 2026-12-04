// Command agibot-g2-sim is the registry module that carries AgiBot's G2 robot
// files to a machine. It serves no models yet: the simulated robot lives in
// the viam-labs:isaac-sim module's process, which loads the USD from this
// module's unpacked folder. G2-specific services can be added here later.
package main

import "go.viam.com/rdk/module"

func main() {
	module.ModularMain()
}
