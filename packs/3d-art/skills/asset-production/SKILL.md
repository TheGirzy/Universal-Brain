---
name: asset-production
description: Produce and check 3D assets from source to final place - geometry, textures, materials, rig, animation, export and import. Use when a model, texture or animation must be made or changed and must work in an engine, renderer, printer or shop.
---
# Asset production

How it must look is in [3d-art-direction](../3d-art-direction/SKILL.md): read that first. This skill is about an asset that works.

## 1. Agree the numbers first

Style and limits are the project's: write them once in a project document (first asset: propose them, the owner says yes) and refer to it. An asset spec names: real size, unit and scale; pivot and forward direction; budget of triangles and materials; texture size and density (pixels per metre) and filtering; parts that move; file names; source and export format. Try the way from tool to final place with a cube before you build the real thing.

## 2. Build

- **Source stays editable.** Keep the source file, textures and the script that made it, next to the export. Make each repair in the source, then export again.
- **Pivots** at the real joint, for a loose object at the bottom centre. Moving parts are separate and named by what they are.
- **Textures** with the same density on all parts, the palette of the project, enough padding, and the import settings that the style needs (pixel art: no smoothing, no compression that smears).
- **Materials:** as few as possible, shared and from one place.
- **What emits light** is its own part with its own material, on when the light is on. The light follows the openings of the lamp: a hood or a wall stops it.
- **Animation:** a clear start and end, a loop without a jump, weight and expectation in the motion. Sound follows its moments.
- **Variants:** something that stands in a row or grid needs enough variants that the same mark does not return in one view. A mirrored copy counts as the same variant.

## 3. Check for defects

- Closed where it should be closed; no holes, wrong normals, double or lost faces, parts that flicker in each other.
- Every part stands on, hangs from or is fixed to something.
- UVs without unwanted stretch, seams or bleeding, looked at from the real distance.
- Moving parts over their full range: nothing cuts through or comes loose. Prove a motion by playing it; a few stills are too little.
- No visible repeat of a texture: look at the placed surface from where people stand, find the most striking mark and search for it again.

## 4. Done when

1. Source, textures and export are at the agreed paths and the rights of everything in them are clear.
2. Size, pivot, direction, names and budget are measured after the import, in the place where it is used.
3. The capture sheet and the review of [3d-art-direction](../3d-art-direction/SKILL.md) section 9 are done, and section 10 for its place.
4. It was seen in its real place, in the real light, at the real distance, without new errors. For print or production: the checks of the slicer or supplier pass.
5. Things made from it (icon, thumbnail, sound, collision) are renewed.

A check that you could not do is UNVERIFIED.
