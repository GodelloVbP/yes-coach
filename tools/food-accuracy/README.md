# Food accuracy test (not run yet)

Question: does the Yes Coach way of logging food from a photo (the AI names foods and grams, the app's
NEVO/USDA tables give the nutrients) land closer to the truth than letting the AI guess the calories?

Ground truth: Nutrition5k (Google), cafeteria plates photographed from above with every ingredient weighed.
Metadata: https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset/metadata/dish_metadata_cafe1.csv
Photo:    https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset/imagery/realsense_overhead/<dish_id>/rgb.png

Plan:
1. Take 60 random dishes that have an overhead photo (fixed seed, list saved here).
2. Arm A, "AI guesses": the same model gets the photo and returns total kcal and protein.
3. Arm B, "Yes Coach": the same model gets the photo and returns foods and grams only; each food is
   matched with the app's own search (foodsearch.js) and the nutrients come from the tables.
4. Score both on mean absolute error and mean absolute % error for kcal and protein; report the median too.

Known bias: Nutrition5k computes its totals from USDA values, and USDA is one of our tables, so arm B has a
home advantage on the per-gram numbers. Most of the error with a photo is the portion guess, which both arms share.

Needs: ANTHROPIC_API_KEY as an environment variable (about 120 requests with images, a few dollars).
It does not test other apps (Cal AI, MyFitnessPal): those are phone apps behind accounts.
