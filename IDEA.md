# Idea

The joke is the gap between the face and the evidence. So the cat's
face does all the acting — huge green eyes looking pointedly away from
the mug, raised brows, a tiny round "who, me?" mouth, one front leg
placed with exaggerated neatness — and everything around it tells the
truth:

- the other paw is still frozen in the air, toe beans to the viewer,
  coffee dripping off it;
- a cream paw-print is stamped right in the middle of the spill, with
  a fainter trail of coffee paw-prints leading away;
- coffee splatter on the cat's cheek, denied;
- the mug is freshly down: mouth toward the viewer, coffee still
  pouring out, steam still rising, spoon flung aside;
- the room stays calm and sunny (window, books, plant, a fish picture)
  so the one chaotic corner reads instantly.

Composition: cat large and centre-left, mug and spill lower-right, the
raised paw bridging the two — eye goes face → paw → mug → spill in one
glance.

Craft: hand-rolled rasteriser (ellipses, scanline polygons, ribbons,
rotated shapes via signed distance) at 2x supersampling, box
downsampled to 1024x1024, PNG written with zlib/struct. No PIL, no
embedded raster data — every pixel is computed from the scene
description in `main.py`.

Iterations from looking at the render: clipped the window hills to the
pane, raised the mug handle so it reads as a handle, made the steam
wavier and fainter, moved the paw-print into the spill where it shows,
and removed a saucer and droplets that read as clutter.

Independent revision pass: pupils jammed further left-and-up so the
side-glance reads at thumbnail size, plus one guilty sweat drop by the
ear; the mug handle shrunk from a padlock shackle to a loop hugging
the body, with clatter marks where it just landed; steam thinned so it
no longer hangs like string; the spill's cast shadow faded back so the
puddle itself (irregular lobes, window-light sheen, splash droplets)
is the dark shape, with three cream paw-prints pressed into it,
shrinking toward the cat; coffee splatter moved onto the muzzle edge
where it shows; right whiskers shortened clear of the raised paw; the
cropped foreground book removed and the tail tip / hind feet tidied so
the bottom-left corner stops competing with the spill.

Second revision pass: the head outline's bottom arc erased where head
meets body (it read as a chin strap), chest fluff softened from crown
spikes to shallow scallops, and the neat front leg run up under the
head so no rounded cap floats on the belly, with a leg stripe and the
hind feet spread wider so the three feet stop reading as a row; mug
handle lowered to an asymmetric arch with both feet buried in the
body; steam rebuilt as two tapering, upward-fading curls clear of the
raised paw; the pour narrowed to a tapering stream with a sheen line;
paw-prints toned from bright cream to coffee-stained tan with toes
tucked to the pad; spoon darkened to steel grey; sun halo drawn
behind the sun; vignette extended to all four edges.
