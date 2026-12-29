# ACT-R-Gaze

## Folder structure
In the current folder structure expected by the files, all files are in a folder "perception" within the ACT-R folder. Only the model data is taken from a seperate "models_data" folder. The structure in this repository is only for an easier overview of the different parts.

## Different models
There are four different ACT-R models sharing the same core principles but varying regarding the learning mechanisms.
1. Exact: Stores everything including exact pupil offset
2. Noisy: Adds noise to the exact model in the information saving process
3. Outer bounds: Only learns the outer bounds / edges and potentially adjusts the search area accordingly (independent of feedback)
4. None: No learning, feedback does not matter and nothing is learned

If you don't want to adjust anything in the files, you can simply place the current model file in the same directory as the perception.py file and name it "model-perception.lisp".

## Run the environment and model
ACT-R must be installed and opened. Afterwards, you must run (in this order)...
1. python eye_render.py
2. python prepare_images.py
3. python -i perception.py

and then start your model with "start()"

In the perception.py file, the feedback order can be adjusted using the ID.
A display-timing.csv is automatically created, if necessary. Otherwise, the current run is added to an existing file.
The file "actr.py" needs to exist but should not need to be opened or run separately. The "perception.py" file needs it.

## Analysing model and human performance
* analyse_accuracy_models_combined.Rmd reads model data from a separate models_data folder (not included in github due to the size, needs to be created using the models as described above)
* df_block_combined_ID is the preprocessed human data including the accuracy per block and participant (the file should be in the same folder as the analysing script)
