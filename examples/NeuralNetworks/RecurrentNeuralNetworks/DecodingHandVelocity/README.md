# Decoding Hand Velocity from Neural Activity with a GRU

The following example shows how to use Bonsai.ML.Torch to train a recurrent neural network on recorded data and to run the trained network online. The model is a gated recurrent unit (GRU) network, which decodes the hand velocity of a monkey performing a reaching task from the spiking activity of its motor cortex. The example has two workflows. The first trains the decoder on a batch of spike counts and hand velocity and saves it. The second loads the saved decoder and decodes hand velocity online, one time bin at a time, from spike counts that were not used for training.

## Download the Dataset

To run the example, you need to download the dataset from DANDI and transform the raw spike data into binned spike counts. The example provides a python script and `uv` environment to download and transform the raw data. First, make sure `uv` is installed on your computer, which you can do by following the guide [here](https://docs.astral.sh/uv/getting-started/installation/).

Next, open up a terminal and run the following commands.

```bash
cd examples/NeuralNetworks/RecurrentNeuralNetworks/DecodingHandVelocity
uv run download_data.py
```

The recording holds the spikes of 142 neurons in the motor and premotor cortex, together with the velocity of the hand. The script counts the spikes of each neuron in time bins of 20 ms, takes the square root of the counts, and averages the hand velocity, in metres per second, within the same bins. It then splits the recording in time and saves the files to the `datasets` folder. The first 80% of the recording is used to train the decoder, and the remaining 20% is held out for online decoding. The hand velocity of each part is saved alongside its spike counts in a file ending in `_hand_vel.bin`.

## Model Specification

At each time bin $t$, the decoder receives the vector of spike counts $x_t$ of the 142 neurons and returns an estimate $\hat{v}_t$ of the two components of hand velocity. It has two GRU layers with 64 hidden units each. A GRU layer combines its input $x_t$ with its previous hidden state $h_{t-1}$ through a reset gate $r_t$ and an update gate $z_t$ to compute the next hidden state $h_t$:

$$
r_t = \sigma(W_{ir} x_t + b_{ir} + W_{hr} h_{t-1} + b_{hr})
$$

$$
z_t = \sigma(W_{iz} x_t + b_{iz} + W_{hz} h_{t-1} + b_{hz})
$$

$$
n_t = \tanh(W_{in} x_t + b_{in} + r_t \odot (W_{hn} h_{t-1} + b_{hn}))
$$

$$
h_t = (1 - z_t) \odot n_t + z_t \odot h_{t-1}
$$

The second layer takes the hidden state of the first layer as its input. During training, dropout with a probability of 0.2 is applied between the two layers. A fully connected layer reads the hand velocity out of the hidden state of the second layer:

$$
\hat{v}_t = W h_t + b
$$

The hidden state carries the recent history of the neural activity, so the estimate at time $t$ depends on the spike counts up to and including time $t$ and on none that follow. The decoder is therefore causal and can run online as the spike counts arrive.

The decoder is trained on windows of 100 consecutive time bins, which is 2 seconds of the recording. Each optimization step draws 16 windows which start at random times in the training data, and the hidden state starts at zero at the beginning of every window. The loss is the mean squared error (MSE) between the decoded and the measured hand velocity over all time bins of the batch:

$$
L = \frac{1}{N}\sum_{i=1}^N |v_i - \hat{v}_i|^2
$$

## Training the Decoder

The workflow for training the decoder is shown here:

:::workflow
![Train Decoder](TrainDecoder.bonsai)
:::

The workflow can be broken down into the following sections.

1. `LoadData` - Loads the spike counts and the hand velocity of the training data, each as a single matrix, and converts them into `Tensor` objects. Each tensor is cut into every window of 100 consecutive time bins it contains, which gives one tensor of spike counts with the shape (windows, 100, 142) and one of hand velocity with the shape (windows, 100, 2). The windows are views of the same data, so they take up no additional memory. The pair is shared through the `TrainingWindows` subject.
2. `Criterion` - The loss function, which computes the mean squared error.
3. `Decoder` - Creates the model with `CreateModule`, which builds a single module out of the modules inside it. The module has two inputs, the spike counts with the shape (batch size, sequence length, 142) and the initial hidden state with the shape (2, batch size, 64). Both go through a `GatedRecurrentUnit` module, and the output of that module goes through a `Linear` readout layer. The module returns the decoded hand velocity, with the shape (batch size, sequence length, 2), together with the final hidden state. The model is shared through the `Decoder` subject.
4. `Optimizer` and `Scheduler` - The Adam optimizer is created with the parameters of the model and a learning rate of 0.001. A linear learning rate scheduler lowers the learning rate to a tenth of that value over the 2000 optimization steps.
5. Batches - A `Timer` drives the optimization steps. It waits one second before its first tick, so that the rest of the workflow has started by the time the first batch arrives. On each tick, `UniformIntegers` draws the indices of 16 windows, and the windows with those indices are selected from the `TrainingWindows` to form a batch, which is shared through the `Batch` subject. The `MaxValue` property of `UniformIntegers` is set to the number of windows in the training data. `Take` ends the training after 2000 batches.
6. Training - The spike counts of each batch are paired with a hidden state of zeros and go through the model with `Forward`. The decoded hand velocity is paired with the measured hand velocity of the batch and goes through the criterion to compute the loss. `Backward` then computes the gradients of the loss, `OptimizationStep` updates the parameters of the model, `ZeroGradient` clears the gradients for the next batch, and `SchedulerStep` advances the learning rate scheduler.
7. Saving - After the last optimization step, `SaveModuleState` writes the parameters of the model to the `datasets/HandVelocityDecoder.bin` file, replacing any parameters saved there previously.
8. Visualizer - Plots the loss of each batch in a rolling graph.

When you start the workflow, a window will pop up with the title `Loss` and the loss of each batch will be displayed as the decoder is trained. The loss drops quickly over the first few hundred batches and then decreases slowly. The training takes a few minutes on a CPU and is finished when the loss stops updating.

## Online Decoding

Once the decoder has been saved, it can be used to decode hand velocity from new data as it arrives. The workflow for online decoding is shown here:

:::workflow
![Online Decoding of Hand Velocity](OnlineDecoding.bonsai)
:::

The first group node, `LoadModel`, creates a module with the same structure as the one that was trained and uses the `LoadModuleState` node to read the parameters that were saved by the `TrainDecoder` workflow into it. The `SetTrainingMode` node switches the module to the `Evaluation` mode, which turns off the dropout between the GRU layers. The model is passed to a `BehaviorSubject` called `Decoder`. The group also creates a hidden state of zeros with the shape (2, 1, 64), which is passed to a `BehaviorSubject` called `HiddenState`.

The `LoadData` group node loads the held-out dataset and produces a sequence of binned spike counts, one spike count vector for each time bin, at the rate of 50 time bins per second at which they were recorded. Each spike count vector gets converted into a `Tensor` object with the shape (1, 1, 142), which is a batch of one sequence with a single time bin. The hand velocity of the held-out dataset is read in the same way, and each spike count vector is paired with the hand velocity measured in the same time bin. The pairs feed into a `PublishSubject` called `HeldOutData`. A `DelaySubscription` node starts the playback one second after the workflow, so that the rest of the workflow has started by the time the first time bin arrives.

The `DecodeHandVelocity` group node contains the inference pipeline. Each spike count vector is paired with the latest `HiddenState` and goes through the model with `Forward`, inside an `ObserveWithNoGradientTracking` sequence since no gradients are needed. The model returns the decoded hand velocity for that time bin and the new hidden state. The new hidden state is written back to the `HiddenState` subject, where it is picked up by the next spike count vector. This way the model reads the recording one time bin at a time and gives the same result as it would by reading the whole recording at once. The measured hand velocity is not used by the model. It is only paired with the decoded hand velocity for comparison, and the two are shared through the `HandVelocity` subject.

The `Visualizer` group node plots the measured and the decoded hand velocity in two rolling graphs, one for each component of the velocity, which are arranged in a table layout and displayed by the `VisualizerWindow` node. Each graph shows the last 10 seconds.

When you start the workflow, a window will pop up with the title `HandVelocity`. The top graph displays the x component of the hand velocity and the bottom graph displays the y component, each with the measured velocity in red and the decoded velocity in blue. On the held-out dataset, the decoded velocity accounts for roughly 70% of the variance of the measured velocity.
