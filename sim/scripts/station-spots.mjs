
// Where the camera stands for each station's picture on the Play screen (station-pictures.mjs).
// at and look are [along, across, up] in metres from the middle of the platform: along the way the
// train runs, across toward the platform's side, up from the rail. The platform's floor is 1.07 m
// up, so a standing eye is near 2.7. train moves the train's front from its stopping mark: -60 is
// 60 m short of it, still coming in. direction 'south' takes the picture from the Millbrae train
// in the morning, for the stations where hardly anybody waits for a Richmond one. settle is how many
// frames pass first: at the trip's first stop, riders on their way aboard need longer to be gone.

// The four every station is tried from first.
const ANY = {
  arriving: { at: [42, 3.6, 2.75], look: [-20, 1.2, 2.3], fov: 40, train: -70 },
  alongside: { at: [-30, 4.2, 2.8], look: [30, 2.6, 2.4], fov: 46 },
  across: { at: [20, 8.5, 2.8], look: [-25, 1.5, 2.2], fov: 48 },
  front: { at: [104, 4.4, 2.6], look: [70, 0.6, 2.3], fov: 42 },
};

/** Spots to choose between, by station; `any` for one not listed. The first one's direction and time go for them all. */
export const TRIAL_SPOTS = {
  any: ANY,
  // Powell St: the blue wrapped columns are columns 1 and 4, about 85 and 53 m along; the installed view sees none.
  M30: {
    s_end: { at: [96, 3.4, 2.6], look: [-20, 0.4, 2.6], fov: 46, train: -62, direction: 'south' },
    s2_cab30: { at: [96, 3.4, 2.6], look: [-20, -0.4, 2.6], fov: 46, train: -30 },
    s3_cab20: { at: [96, 3.4, 2.6], look: [-20, -0.8, 2.6], fov: 46, train: -20 },
    s4_cab40: { at: [96, 3.4, 2.6], look: [-20, -0.4, 2.6], fov: 46, train: -40 },
    s5_up: { at: [96, 3.4, 3.2], look: [-20, -0.4, 2.4], fov: 46, train: -30 },
    s6_back: { at: [100, 3.2, 2.6], look: [-20, -0.4, 2.6], fov: 44, train: -30 },
  },
  // Riders stood close by the camera at these three, at San Bruno and at Embarcadero.
  R60: {
    a_past: { at: [14, 3.4, 2.7], look: [-40, 0.2, 2.6], fov: 44, train: -86, direction: 'south' },
    b_far: { at: [60, 4.6, 2.8], look: [0, 0.6, 2.6], fov: 42, train: -40 },
    c_far_near: { at: [54, 3.2, 2.8], look: [-6, 0.2, 2.6], fov: 42, train: -46 },
    d_back: { at: [46, 2.6, 2.7], look: [-14, -0.6, 2.6], fov: 42, train: -54 },
  },
  M10: {
    a_wide: { at: [36, 6.4, 2.7], look: [-20, 1.6, 2.6], fov: 46, train: -62, direction: 'south' },
    b_back: { at: [56, 3.6, 2.7], look: [0, 0.8, 2.6], fov: 44, train: -42 },
    c_farther: { at: [76, 3.6, 2.7], look: [20, 0.8, 2.6], fov: 44, train: -22 },
    d_ahead: { at: [16, 3.6, 2.7], look: [-40, 0.8, 2.6], fov: 44, train: -82 },
    e_higher: { at: [36, 3.4, 3.5], look: [-20, 0.8, 2.5], fov: 46, train: -62 },
    f_end: { at: [96, 3.6, 2.7], look: [50, 0.8, 2.6], fov: 44, train: -6 },
  },
  M40: {
    a_wide: { at: [-30, 6.4, 2.8], look: [30, 3.4, 2.4], fov: 46 },
    b_back: { at: [-44, 4.6, 2.8], look: [16, 2.8, 2.4], fov: 46 },
    c_ahead: { at: [-20, 4.6, 2.8], look: [40, 2.8, 2.4], fov: 46 },
    d_arriving: { at: [42, 3.6, 2.75], look: [-20, 1.2, 2.3], fov: 44, train: -70 },
    e_farther: { at: [62, 3.6, 2.75], look: [0, 1.2, 2.3], fov: 44, train: -50 },
    f_front: { at: [90, 4.4, 2.6], look: [50, 0.8, 2.3], fov: 44, train: -20 },
  },
  W30: {
    a_now: { at: [104, 3.4, 2.6], look: [70, 0.8, 2.6], fov: 40, direction: 'north', time: '07:30' },
    b_higher: { at: [104, 3.4, 3.6], look: [70, 0.8, 2.6], fov: 42 },
    c_ahead: { at: [92, 3.4, 2.7], look: [58, 0.8, 2.6], fov: 42, train: -12 },
    d_farther: { at: [80, 3.4, 2.7], look: [46, 0.8, 2.6], fov: 42, train: -24 },
    e_back: { at: [112, 3.0, 2.7], look: [76, 0.4, 2.7], fov: 40 },
    f_wide: { at: [70, 3.4, 2.8], look: [30, 0.8, 2.8], fov: 48, train: -34 },
  },
  // Embarcadero and Montgomery St: the riders stand the same way every run, and one stood at the lens of each.
  M16: {
    // the circle reliefs on the track wall, from the front end, past the riders there
    a_past: { at: [91.5, 2.6, 2.7], look: [55, -1.2, 2.5], fov: 50, train: -25 },
    b_past_far: { at: [91.5, 2.6, 2.7], look: [55, -1.2, 2.5], fov: 50, train: -40 },
    c_edge: { at: [90, 2.1, 2.7], look: [54, -0.8, 2.5], fov: 50, train: -30 },
    d_end: { at: [100, 2.2, 2.7], look: [64, -1.2, 2.5], fov: 48, train: -20 },
  },
  // Balboa Park: the stone kiosk filled the right of the 07:30 picture, and the morning left it dark; at noon,
  // from past the kiosk (it stands 45 to 61 m along), toward the name sign and the skylit canopy.
  M80: {
    m_back_sign: { at: [78, 1.6, 2.8], look: [10, 3.4, 3.6], fov: 48, train: -44, direction: 'north', time: '12:00' },
    n_far_back: { at: [95, 1.4, 2.8], look: [20, 0.6, 3.4], fov: 36, train: -44 },
    p_north: { at: [64, 3.0, 2.8], look: [110, 0.0, 3.4], fov: 46, train: -20 },
    q_north_up: { at: [64, 1.4, 3.2], look: [110, 1.4, 4.0], fov: 48, train: -20 },
    r_north_wall: { at: [66, 5.0, 2.8], look: [110, 0.4, 3.4], fov: 50, train: -20 },
    s_back_high: { at: [86, 2.0, 4.2], look: [10, 1.6, 2.6], fov: 40, train: -44 },
  },


  M20: {
    a_now: { at: [32.8, 3.0, 2.6], look: [-20, 0.4, 2.5], fov: 46, train: -62 },
    b_back: { at: [42, 3.0, 2.6], look: [-20, 0.4, 2.5], fov: 44, train: -62 },
    c_ahead: { at: [25, 3.0, 2.6], look: [-28, 0.4, 2.5], fov: 46, train: -62 },
    d_wider: { at: [32.8, 4.8, 2.7], look: [-20, 1.0, 2.5], fov: 46, train: -62 },
    e_higher: { at: [32.8, 3.0, 3.4], look: [-20, 0.4, 2.3], fov: 46, train: -62 },
    f_back_wider: { at: [42, 4.8, 2.7], look: [-20, 1.0, 2.5], fov: 44, train: -62 },
  },
  // 19th St: the hanging name sign stood half behind a blue brick pillar from the arriving spot.
  K20: {
    a_turned: { at: [42, 3.0, 2.75], look: [-20, 3.4, 2.6], fov: 46, train: -70 },
    b_back: { at: [60, 3.0, 2.75], look: [-20, 2.4, 2.6], fov: 40, train: -70 },
    c_across: { at: [20, 2.0, 2.8], look: [-25, 7.5, 2.8], fov: 48, train: -70 },
    d_along: { at: [-30, 3.0, 2.8], look: [30, 1.0, 3.0], fov: 46 },
    e_front: ANY.front,
    f_now: ANY.arriving,
  },
  // At SFO the doors open on both sides, and on the leg from Millbrae the riders for Richmond wait on the right.
  Y10: { a: { at: [104, -4.4, 2.6], look: [70, -0.8, 2.4], fov: 42 }, b: { at: [42, -4.0, 2.7], look: [-20, -1.4, 2.4], fov: 42, train: -70 }, c: { at: [-30, -4.4, 2.8], look: [30, -2.8, 2.6], fov: 46 }, d: { at: [84, -3.2, 2.6], look: [44, -0.8, 2.5], fov: 46, train: -22 } },
};

/** The spot chosen for each station, and what it is for. */
export const SPOTS = {
  W40: { at: [104, 2.6, 2.6], look: [70, -2.8, 2.9], fov: 42, train: 10, direction: 'north', time: '07:30' }, // Millbrae: the white canopies like sails
  Y10: { at: [84, -3.2, 2.6], look: [44, -0.8, 2.5], fov: 46, train: -22 }, // SFO: the train's front, with the windows down the other side
  W30: { at: [80, 3.4, 2.7], look: [46, 0.8, 2.6], fov: 42, train: -24, direction: 'north', time: '07:30' }, // San Bruno: the arch over the stairs
  W20: { at: [84, 3.2, 2.6], look: [44, 0.8, 2.5], fov: 46, train: -22, direction: 'north', time: '12:00', settle: 900 }, // South San Francisco: the arched roof, the red band and the ribbed walls
  W10: { at: [104, 3.2, 2.6], look: [70, 0.4, 2.8], fov: 44, direction: 'south' }, // Colma: the orange columns and the name on the beam
  M90: { at: [84, 3.2, 2.6], look: [44, 0.8, 2.5], fov: 46, train: -22, direction: 'south' }, // Daly City: the houses on the hill
  M80: { at: [64, 3.0, 2.8], look: [110, 0.0, 3.4], fov: 46, train: 0, direction: 'north', time: '12:00' }, // Balboa Park: the concrete relief on the walls and the name signs under the noon sky, from just north of the stone kiosk
  M70: { at: [66, 3.0, 2.7], look: [20, 0, 2.7], fov: 44, train: -40, direction: 'north', time: '07:30' }, // Glen Park: the stone wall and the coloured ceiling
  M60: { at: [86.5, 8.2, 2.6], look: [74, 0.8, 2.7], fov: 50, train: -3 }, // 24th St/Mission: the name over the platform and the tiled wall
  M50: { at: [88.5, 8.2, 2.6], look: [76, 0.8, 2.7], fov: 50, train: -1 }, // 16th St/Mission: the name over the platform and the tile mural
  M40: { at: [90, 4.4, 2.6], look: [50, 0.8, 2.3], fov: 44, train: -20 }, // Civic Center: the marble platform to the stairs, a train coming in
  M30: { at: [30, 3.4, 2.5], look: [-20, 0.0, 2.6], fov: 48, train: -62 }, // Powell St: the orange band and the brick floor
  M20: { at: [42, 3.0, 2.6], look: [-20, 0.4, 2.5], fov: 44, train: -62 }, // Montgomery St: the name sign and the brick floor, from back past the riders
  M16: { at: [91.5, 2.6, 2.7], look: [55, -1.2, 2.5], fov: 50, train: -25 }, // Embarcadero: the circle reliefs on the track wall under dark beams, a train on each side
  M10: { at: [56, 3.6, 2.7], look: [0, 0.8, 2.6], fov: 44, train: -42, direction: 'south' }, // West Oakland: the teal roof over the open platform
  K10: ANY.alongside, // 12th St: the brick columns with people on their seats
  K20: { at: [42, 3.0, 2.75], look: [-20, 3.4, 2.6], fov: 46, train: -70 }, // 19th St: the blue brick, the yellow openings and the hanging name sign whole, clear of the pillar
  K30: { ...ANY.front, direction: 'south' }, // MacArthur: the platform in the middle of the freeway
  R10: { at: [76.5, 4.6, 2.6], look: [36, 1.0, 2.6], fov: 46, train: -32, direction: 'south' }, // Ashby: the ribbed vault and its lights
  R20: ANY.arriving, // Downtown Berkeley: the brick bays and the round opening above
  R30: { at: [30, 3.4, 2.5], look: [-20, 0.0, 2.6], fov: 48, train: -62, direction: 'south' }, // North Berkeley: the curved walls and the red floor
  R40: { ...ANY.front, direction: 'south' }, // El Cerrito Plaza
  R50: { at: [99, 3.4, 2.6], look: [65, 0.8, 2.5], fov: 42, direction: 'south' }, // El Cerrito Del Norte: the hills behind
  R60: { at: [46, 2.6, 2.7], look: [-14, -0.6, 2.6], fov: 42, train: -54, settle: 450, direction: 'south' }, // Richmond: the orange beams and the name on the shelter
};
