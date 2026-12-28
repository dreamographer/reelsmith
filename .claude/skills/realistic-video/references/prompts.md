# Realistic Video: Global Prompt

Source: https://www.instagram.com/p/DhXkgppKZ80/ (12 keywords, shown one by one on the same shot).
Rule: never write "make it realistic". Name the physical effect you want to see.

## The 12 keywords

| # | Keyword | On-screen note in the reel | Write it as something visible |
|---|---|---|---|
| 1 | Procedural textures | Dirt, rust, wet tar | dust, rust, stains and wear on every surface |
| 2 | Normal map | Folds and dents you can feel | fine surface relief: creases, dents, grain |
| 3 | Roughness | Dull paint, shiny wet road | matte and glossy areas clearly differ |
| 4 | Golden hour sun | One low, warm light | a single low, warm sun as key light |
| 5 | Soft shadows | Now it sits on the road | long soft-edged shadows touching the subject |
| 6 | Ambient occlusion | Dark in every gap | darkening in gaps, seams and contact points |
| 7 | Subsurface scattering | Sun glows through the hood | light glowing through thin material, leaves, skin |
| 8 | Reflections | Puddles become mirrors | accurate reflections in water, glass and metal |
| 9 | Volumetric fog | Now there's distance | haze that fades the background, visible light shafts |
| 10 | Bloom | The lamps glow | gentle glow around lamps and bright highlights |
| 11 | Motion blur | Moves like a real camera | natural 180-degree shutter blur on moving parts |
| 12 | ACES tone mapping | Film colours | filmic contrast, soft highlight roll-off, rich colour |

## A. Prompt for AI video generators

Replace the [BRACKETS]; keep the rest.

```text
[SUBJECT] [ACTION] in [LOCATION]. [SHOT TYPE], [CAMERA MOVE], [LENS, e.g. 35mm].

Surfaces: detailed, naturally worn textures with dust, stains and small imperfections suited to each material. Fine normal-map-level relief, with visible creases, dents and grain. Varied roughness: matte areas stay dull, wet or polished areas shine.

Light: golden hour sun, one low, warm key light from [DIRECTION]. Long soft shadows that stay attached to the subject and ground it. Ambient occlusion darkens gaps, seams and contact points. Subsurface scattering lets sunlight glow through thin fabric, leaves and skin.

Atmosphere: accurate reflections in puddles, glass and metal that match the scene. Light volumetric fog adds depth and softens the distance. Subtle bloom around lamps and bright highlights.

Camera and colour: natural motion blur from a 180-degree shutter, 24 fps, steady physical camera movement with real weight. ACES-style filmic tone mapping, soft highlight roll-off, detail kept in the shadows.

Keep the subject's shape, proportions, colours and markings consistent in every frame. Wheels, limbs and contact with the ground move with correct physics.
```

### Negative prompt (only if the tool has that field)

```text
flat lighting, plastic surfaces, uniform gloss, clean untextured materials, floating subject, missing contact shadows, mismatched reflections, oversaturated colours, blown highlights, heavy glow, flicker, warping, morphing, sliding wheels, cartoon look
```

### Short version (tools with tight limits)

```text
[SUBJECT] [ACTION] in [LOCATION], [CAMERA MOVE]. Worn detailed textures, fine normal-map relief, varied roughness, golden hour sun, soft contact shadows, ambient occlusion, subsurface scattering, accurate reflections, light volumetric fog, subtle bloom, natural motion blur, ACES filmic tone mapping. Consistent subject, correct physics.
```

## B. Prompt for Claude + Blender (the reel's method)

```text
Build [SCENE] in Blender with Python and animate [ACTION]. Keep the model, layout and camera path fixed, then apply these passes in order, rendering a test frame after each:
1. Procedural textures: noise-driven dirt, rust and wetness on each material.
2. Normal/bump detail: folds, dents and grain.
3. Roughness variation: dull paint, glossy wet areas.
4. Golden hour sun: one low, warm sun lamp and a matching sky.
5. Soft shadows: increase the sun's angular size.
6. Ambient occlusion: darken gaps and contact points.
7. Subsurface scattering or translucency: thin fabric, leaves, skin.
8. Reflections: mirror-like puddles, glass and metal.
9. Volumetric fog: low density, for depth.
10. Bloom: subtle, on lamps and highlights only.
11. Motion blur: 180-degree shutter (0.5 frame).
12. ACES tone mapping: use an ACES view transform if this Blender version has one, otherwise AgX.
Show me the test frames before the final render.
```

## Tips

- Golden hour, fog and puddles set a look. For a night, indoor or overcast shot, swap keywords 4, 8 and 9 for the real light source and conditions.
- If a result looks overdone, cut bloom and fog first.
