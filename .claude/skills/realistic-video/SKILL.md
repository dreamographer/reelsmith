---
name: realistic-video
description: >-
  Writes prompts that make AI video or Blender animation look realistic, using
  12 named rendering keywords (procedural textures, normal map, roughness,
  golden hour sun, soft shadows, ambient occlusion, subsurface scattering,
  reflections, volumetric fog, bloom, motion blur, ACES tone mapping). Use
  whenever the user wants a realistic, photoreal, cinematic or lifelike video,
  clip, shot or 3D scene, asks for a video prompt for a generator such as Veo,
  Kling, Runway, Seedance or Higgsfield, or says a video or render looks fake,
  flat, plastic or like a cartoon, even if they never say "prompt". Not for
  flat motion graphics, captions, charts, or deliberately stylised or anime
  looks.
---

# Realistic Video

"Make it realistic" gives a model nothing to act on. Name the physical effects that make a shot look real, and describe each one as something visible in this scene.

## Steps

1. Get the subject, action and location from the request. Choose sensible defaults for shot, camera move, lens and light direction, and state them. Ask only if the subject itself is unclear.
2. Read `references/prompts.md` and pick the template:
   - AI video generator: template A, or the short version if the tool has a tight limit. Send the negative prompt only if the tool has a field for it.
   - Blender or other code-built 3D: template B, one pass at a time with a test frame after each, so a bad pass is easy to spot.
3. Fill every bracket and rewrite the generic lines for this scene. "Rust along the wheel arches" steers a model better than "detailed textures".
4. Cover all 12 keywords, adapting any that contradict the scene. Golden hour, puddles and fog are one look, not a requirement: at night use the real light sources, indoors use window or lamp light, and on a dry set put reflections in glass or metal.
5. Keep bloom and fog subtle. They are the first things to look overdone.
6. If the user gave a reference image, describe motion, light and camera, and do not contradict what the image already shows.

## Output

Give the finished prompt in one code block with no brackets left, then one line listing the defaults you chose. Generating video can spend the user's credits, so only generate when they asked for the video itself, not just the prompt.

## Fixing a video that looks fake

Match the symptom to the missing keyword, and change only that:

| Symptom | Add or strengthen |
|---|---|
| Subject floats | soft shadows, ambient occlusion |
| Looks like plastic | roughness variation, procedural textures, normal map |
| Skin, leaves or cloth look dead | subsurface scattering |
| Flat, no depth | volumetric fog, one clear key light |
| Movement looks digital | motion blur |
| Harsh or cheap colour | ACES tone mapping, less bloom |
