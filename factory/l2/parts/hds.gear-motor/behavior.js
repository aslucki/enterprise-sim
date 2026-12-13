// A gear motor riding on its carrier: passive cargo, so there is nothing to simulate.
definePart({
  params: {
    mass: { type: 'number', default: 3, min: 0.5, max: 20, step: 0.1, label: 'Mass (kg)' },
  },
  step() {},
})
