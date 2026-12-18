# Training an autoregressive model online to predict a sine wave

The following example shows how to use Bonsai.ML.Torch to train a linear autoregressive model online. The model predicts the next sample of a sine wave as a weighted sum of the samples that came before it. The example contains two workflows. The first trains the model on a clean sine wave, and the second trains it on a sine wave with added noise.

## Model Specification

The workflow simulates one sample of a sine wave on each tick $t$ of a timer:

$$
y_t = \sin(\omega t), \quad \omega = 0.2
$$

An autoregressive model of order $p$ predicts a sample from the $p$ samples before it, which are called lags. The prediction is a weighted sum of the lags plus a bias, which is a single fully connected layer with $p$ inputs and one output:

$$
\hat{y}_t = b + \sum_{k=1}^{p} w_k \, y_{t-k}
$$

The number of lags $p$ is the `Lags` property of the workflow.

A single sample does not determine the one that follows it, since the sine wave passes through every value once while rising and once while falling. Two samples do. Every sine wave with the frequency $\omega$ satisfies the recurrence:

$$
y_t = 2\cos(\omega) \, y_{t-1} - y_{t-2}
$$

A model with two lags can therefore predict the sine wave exactly, with $w_1 = 2\cos(\omega)$, $w_2 = -1$ and $b = 0$. The weights depend on the frequency of the sine wave and not on its amplitude or phase. With more than two lags there are many sets of weights which predict the sine wave exactly, and training settles on one of them, so the weights of the trained model are not expected to match the recurrence.

The loss is the squared error between the prediction and the sample that arrives next:

$$
L = (y_t - \hat{y}_t)^2
$$

Stochastic gradient descent trains the weights $w_1, \dots, w_p$ and the bias $b$. The model takes one optimization step for each sample.

### Workflow

Below is the example workflow.

:::workflow
![Train autoregressive model](TrainAutoregressiveModel.bonsai)
:::

The workflow can be broken down into the following sections.

1. `Lags` - The number of lags $p$, which is 8 by default. It is exposed as the `Lags` property of the workflow.
2. `Models` - Creates the model and its optimizer. The `Forecaster` module is created with `CreateModule` and takes one sample at a time. Inside it, `BufferCount` collects a sliding window of the $p$ most recent samples, `Stack` and `Reshape` turn the window into a tensor with the shape (1, $p$), and a `Linear` layer computes the prediction, which has the shape (1, 1). The module holds the window, so it emits its first prediction once it has received $p$ samples. The `Lags` property sets both the size of the window and the input size of the layer. The model is shared through the `Model` subject. The optimizer is stochastic gradient descent with a learning rate of 0.05, created with the parameters of the model and shared through the `Optimizer` subject.
3. Simulated data - A `Timer` with a period of 5 ms emits the ticks, which are shared through the `X` subject, and each tick is converted into a sample of the sine wave.
4. Training - Each sample goes through the model with `Forward`, and the prediction is shared through the `Forecast` subject. `Skip` drops the first $p$ samples, so that each prediction is paired with the sample that follows its window, which is shared through the `Y` subject. The prediction and the target go through the mean squared error to compute the loss, which is shared through the `Loss` subject. `ZeroGradient` then clears the gradients of the previous step, `Backward` computes the gradients of the loss, and `OptimizationStep` updates the parameters of the model.
5. Visualizer - Displays the prediction of the model alongside the target, and the loss of each sample.

The loss falls towards zero within the first few hundred samples, after which the prediction overlaps the target.

## Training on a noisy sine wave

The second workflow adds Gaussian noise to each sample of the sine wave:

$$
y_t = \sin(\omega t) + \epsilon_t, \quad \epsilon_t \sim \mathcal{N}(0, \sigma^2)
$$

The noise has a standard deviation of $\sigma = 0.5$. The model reads noisy lags and is trained against a noisy target, as it would be with recorded data.

The noise in the target is independent of the lags, so no model can predict it, and the loss of a single sample varies widely. Its average stays above the variance of the noise, $\sigma^2 = 0.25$, however long the model trains. The noise in the lags changes which weights are best. The weights of the recurrence, $2\cos(\omega)$ and $-1$, would multiply the noise of the two lags they read, giving a prediction noisier than the samples themselves. Smaller weights spread over many lags average the noise instead, and the trained model predicts the underlying sine wave more closely than the noisy samples follow it. A larger number of lags averages the noise over more samples.

The noise also makes the gradient of each sample noisy, so the learning rate is lower than in the first workflow. A window with more lags calls for a lower learning rate still.

Below is the example workflow.

:::workflow
![Train autoregressive model with noise](TrainAutoregressiveModelWithNoise.bonsai)
:::

The workflow has the same sections as the first one, with the following differences.

1. `RNG` - A random number generator created by `ManualSeed` with a seed of 0, which makes the noise the same in every run.
2. `Models` - The `Forecaster` module takes each sample as a tensor. The learning rate of the optimizer is 0.005.
3. Simulated data - Each sample of the sine wave is converted into a tensor and added to a noise sample that `Normal` draws from the generator. The noisy samples are shared through the `Sample` subject.
4. Training - The noisy samples are both the input of the model and, after `Skip`, its targets.
5. Visualizer - Displays the prediction of the model alongside the noisy target, and the loss of each sample.
