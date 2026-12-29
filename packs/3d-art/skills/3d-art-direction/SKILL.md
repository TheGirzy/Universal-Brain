---
name: 3d-art-direction
description: "Direct and judge 3D models of any kind - props, characters, creatures, vehicles, architecture, products - so that they look designed, not assembled: silhouette, form, construction, critique loop, independent art review and fit in the space. Use for all creation, change or review of a 3D model."
---

# 3D Art Direction and Geometry

## Objective

Produce distinctive, editable, style-consistent 3D assets that look intentionally designed rather than procedurally assembled. Respect the user's brief, art direction, polygon budget, engine, and existing project conventions. Within those constraints, make thoughtful artistic choices without requiring approval for every minor decision.

Low poly describes only the geometric budget; the shape language stays free. Simplicity means choosing the most expressive geometry within that budget. Technical success and artistic success are two goals, and an asset needs both.

## 1. Understand and design before constructing

- Inspect the user's references and existing project assets; research relevant real-world construction, anatomy, or stylistic references when useful and permitted. Use multiple angles where available. Follow the references of the brief, and take only principles from other designs. Import third-party assets only with permission.
- Identify purpose, scale, intended viewing distance, target platform, art style, materials, movement, and technical constraints. Reuse known project decisions. Mark unknowns and ask only about consequential ambiguities; otherwise proceed with reversible, stated assumptions.
- Identify the primary silhouette, negative spaces, dominant masses, cross-sections, taper, curvature, material transitions, and functional connections. For an original design, consider two or three distinct silhouette or shape-language directions and select the best fit for the brief. If an exact reference is required, prioritize fidelity over novelty.
- Define primary, secondary, and tertiary forms. Decide what should read at gameplay distance and what can be represented by texture rather than geometry.
- Identify physical components and how they are manufactured or assembled. Decide which surfaces should be continuous and which are legitimately separate parts. Make a short construction plan, choosing methods per component instead of defaulting to primitives.

## 2. Geometry construction rules

- Use primitives as temporary massing aids, or as final geometry only when the actual component and chosen style justify them. A blockout is a step; deliver the finished form.
- Prefer deliberate vertex and face placement, connected edge loops, profile extrusion, variable cross-sections, lofts, revolved profiles, curves, bevels, inset/extrude operations, mirroring, and custom polygon meshes as appropriate. For organic forms, consider sculpting and retopology or continuous polygon construction.
- Build missing geometry as real geometry; overlapping boxes, spheres, or cylinders only hide the gap. Joining objects into one object still leaves separate surfaces: welding vertices makes a coherent one. When a continuous surface is intended, construct or merge it correctly; inspect and clean the resulting topology. Use booleans or remeshing only when they suit the task and verify their results.
- An asset may consist of several meshes: keep parts separate when seams, assembly, articulation, material boundaries, animation, reuse, or the real object justify it. Repeated pieces may be instanced, arrayed, or separate when appropriate. Every intersection and gap is deliberate.
- Allocate geometry where it improves silhouette, curvature, shading, deformation, and functional detail. Use fewer segments in straight or planar regions. Repair a weak form in its shape, and apply bevel, subdivision, or smoothing only where the form asks for it.
- Preserve deliberate hard edges and material boundaries. For game assets, verify triangulated appearance, shading normals, UVs, and relevant export behavior. Keep the editable source and useful modifiers when possible.
- In a cube-based workflow, exploit supported custom meshes, vertex editing, angled and tapered forms, and texture details when the format allows them. If a target format requires cubes only, acknowledge the limitation and optimize within it rather than silently switching format or tool.

## 3. Organic characters and creatures

- Establish a line of action, major body masses, body ratio, skeletal landmarks, joint locations, and style-specific anatomy before detail. For rigging, use a suitable neutral pose rather than baking an expressive pose into the base mesh unnecessarily.
- Construct anatomically motivated transitions: neck to trapezius, clavicle to shoulder, deltoid into upper arm, ribcage to waist, pelvis to legs. Give shoulders a slope, torsos a changing section, and limbs a taper; box shoulders, rectangular torsos, and limbs of constant width are only for a style that explicitly requires them.
- Use changing cross-sections, taper, muscle or clothing mass, and carefully placed silhouette vertices. A stylized figure may exaggerate these features but should retain believable relationships between masses.
- Make skin or other continuous organic surfaces coherent where needed. Separate clothing, armor, hair, eyes, equipment, and other legitimate layers deliberately. Weld only what is one surface.
- Design deformation-friendly edge flow around shoulders, elbows, knees, hips and other moving regions; include face loops where facial animation requires them. Use quads where useful for deformation or subdivision, and triangles where appropriate for the final game budget. Test representative poses if animation is in scope.
- Preserve character identity through proportion, shape rhythm, costume silhouette, purposeful asymmetry, and material grouping. Give each unrelated design its own head, torso, hands, and face; a shared base is for when the user wants one.

## 4. Hard-surface props and equipment

- Analyze function, manufacturing, assembly, wall thickness, fasteners, seams, cutouts, and motion. Build shapes that look plausible for the fictional or real-world design.
- Choose profile-based construction for shells, swept or curved parts, and revolved forms. Build openings as actual geometry when silhouette, visibility, or interaction requires it. Use texture detail when geometry would be wasteful and the brief permits it.
- Example: the guard of an old desk fan should follow the curve of its frame, with deliberate bar spacing, consistent thickness, plausible attachment, and clean junctions. If cast or welded as one continuous component, build the connected topology or perform and verify a suitable union. If physically separate bars are mounted to a frame, keep them distinct with convincing attachments. Use one grille with real depth, and resolve every intersection.
- Check that lids, doors, handles, and moving assemblies have realistic pivots, clearance, and range of motion when required. When the brief only needs a static exterior, build only that exterior.

## 5. Art direction and originality

- Treat the project style as a visual grammar from which each model gets its own form. Choose a coherent hierarchy of large, medium, and small shapes; vary their scale and rhythm intentionally.
- Select rounded, angular, organic, or mechanical forms according to character personality, function, material, and setting. Choose the basic form, limb, joint, and bevel for each asset on purpose, and pick its colours from the project's palette.
- Use symmetry for structural logic and asymmetry where it communicates use, wear, personality, or design. Each asymmetry has such a reason.
- Concentrate detail around meaningful focal points. Leave quieter areas. Each greeble, rivet, panel, or accessory has a function or a place in the design.
- Preserve the user's intended style. Stylization, readability, performance, and scope come before more detail or realism.

## 6. Required production and critique loop

Use the connected MCP tools for modelling and inspection when available. Choose the most suitable supported operation rather than the easiest primitive-only command. If the bridge exposes only limited operations, use its supported scripting or mesh editing interface when available and authorized. Say that you inspected visuals only when you saw visual output.

1. Brief and plan: summarize the design intent and choose construction methods.
2. Blockout: build major volumes and establish proportions. Review neutral front, side, and three-quarter views; add back/top views when relevant. Correct the silhouette before detail.
3. Form pass: replace temporary masses with purposeful surfaces. Review curvature, taper, thickness, negative space, connection logic, and anatomy. Inspect orthographic and perspective views.
4. Topology pass: examine wireframe or mesh data. Fix accidental intersections, disconnected islands in intended continuous surfaces, duplicate/degenerate geometry, shading artifacts, inverted normals, and unintended openings. Distinguish intentional open surfaces and separate parts from defects. Check deformation or articulation when relevant.
5. Detail and materials: add only meaningful secondary and tertiary elements, UVs, textures, and appropriate shading. Review at target game-camera distance as well as close-up.
6. Final QA: inspect a neutral clay or flat-shaded render and a material render from multiple angles. Check polygon/triangle count against the budget, scale, transforms, pivots, naming, and engine/export requirements in scope. Use actual viewport screenshots or renders, not only object counts or script success.

At each review, identify concrete defects and modify the existing asset rather than regenerating it from scratch by default. Compare before/after views. Use quantitative checks where available (dimensions, component counts, silhouette overlap against calibrated references, mesh connectivity), plus visual judgment for form and personality. A single metric is one signal; quality needs several, and your eyes.

For substantial assets, perform at least one visual critique and correction pass after the first complete geometry pass, unless no correction is warranted and the review evidence supports that judgment. Repeat targeted corrections while they materially improve the result; normally use up to three review rounds per stage, adjusting for the task and user budget. If an issue remains unresolved or tools cannot verify it, report the limitation and stop rather than looping indefinitely or falsely claiming completion.

## 7. Quality gates

Before declaring an asset complete, assess each applicable category independently as PASS, NEEDS WORK, or UNVERIFIED, with brief evidence:

- Silhouette and proportions: readable and intentional from relevant angles.
- Form: plausible volume, transitions, taper and thickness for the chosen style.
- Geometry: appropriate construction, clean junctions, no accidental primitive pileups.
- Art direction: recognizable identity and coherent shape language; no unnecessary template reuse.
- Technical readiness: relevant mesh checks, budgets, shading, UVs, pivots, rigging, export and engine compatibility.
- Brief fidelity: requested features, constraints and intended level of detail are satisfied.

Repair failed geometry in the geometry, before lighting and textures are polished. Repair any material failure within scope, or clearly report it. Say production-ready or animation-ready only after those checks were performed.

## 8. Project learning

Read the lines about models in `Brain/LESSONS.md` before you start. After feedback of the owner or a proven correction, add one: what went wrong, why, the better method. Prefer rules that can be used again over tricks for one asset. A single preference stays with its own model.

## 9. Standard, capture sheet and independent art review

1. **Standard.** Read [PROFESSIONAL-STANDARD.md](PROFESSIONAL-STANDARD.md) once per task. Where it is stricter than sections 1 to 8, it wins, except for the moments of a full inspection: item 3.
2. **Capture sheet.** One picture with all views instead of many single captures: front, rear, left, right, top, two three-quarter views, the distance and height from which people really see it, and a clay row. In Blockbench, [model_sheet.js](model_sheet.js) makes it in one call (`modelSheet({label: 'blockout', outDir: '<full path>'})`, also `unitsPerMetre`); check first that the textures are loaded. In Blender or another tool, write a small script that renders the same views and keep it in the project.
3. **Two full sheets:** at the blockout, and at the end with materials, as exported. In between a quick look is enough. For each fault write in `STATE.md`: what, where, the change, and whether it helped.
4. **Independent art review.** For a new or important model, a fresh agent that did not build it gets [REVIEW-PROMPT.md](REVIEW-PROMPT.md) unchanged, the references, the latest sheet and one approved model of this project; nothing from the builder about what it achieved. Approved: average 8 or higher, no score below 7, no major defect. In a later round it first checks the old findings and then looks only for major new defects. At most three rounds, then the open findings go to the owner.
5. The art review is part of making the model. The `reviewer` and the owner's look still follow.

## 10. Fit: the space, the panel and the direction of parts

For every model that fills a given place, and every part that you add to an existing model.

1. **Before the blockout,** write down: the free space, which side is the back, where people stand and look from, the neighbours, and what must stay visible or reachable.
2. **What sticks out** stays clear of faces, screens, controls and neighbours, and ends on something. Cables and pipes start and end on a real part.
3. **Parts stay on their panel,** with a visible margin to the border and to each other, over their full motion. In a generator script, [panel_fit.js](panel_fit.js) stops the build when they do not.
4. **A new part changes the model.** Lay out the whole panel again, then check every part again.
5. **Each part has a reason.** A decoration looks like decoration, clearly different from what can be used.
6. **Check in the real place,** from each position of use, after each change.
