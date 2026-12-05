# Initializing Expectation Maximization with Subspace Identification

In the following example, the `Bonsai.ML.Lds.Torch` package is used to estimate the parameters of a Kalman filter in two steps. The `StochasticSubspaceIdentification` operator first estimates the parameters directly from the observations, without iterating, and the `ExpectationMaximization` operator then refines them. The example uses the simulated dynamical system from the [simulated dynamics example](../SimulatedDynamics/README.md).

### Simulation

The latent state has rotational dynamics:

$$
x(t+1) = \rho \cdot R(\omega) \cdot x(t) + w(t)
$$

where $\rho$ and $R(\omega)$ control the rotational dynamics and $w(t) \sim \mathcal{N}(0, \sigma_1^2 I_2)$ is the process noise. The observations are generated from the latent state as:

$$
y(t) = Cx(t) + d + \epsilon(t)
$$

where $C \in \R^{n,2}$ is the observation matrix projecting the latent state into an $n$ dimensional "neural" space, $d \in \R^{n}$ is a constant offset, and $\epsilon(t) \sim \mathcal{N}(0, \sigma_2^2I_n)$ is added Gaussian noise.

### Running the Workflow

The example workflow is shown here:

:::workflow
![Stochastic Subspace Identification](StochasticSubspaceIdentification.bonsai)
:::

The first group node, `SimulatedDynamics`, implements the simulation logic which creates the rotational dynamics and generates observations from the latent state.

The `LearnParameters` group node collects the first batch of observations and shares it as `ObservationBatch`. The batch is passed to the `StochasticSubspaceIdentification` operator, which estimates the parameters of the model from the covariance between past and future observations. The `MaxLag` property sets how many time steps of past and future observations are compared, and the `TargetNumStates` property sets the number of latent states. The `EstimateObservationOffset` property is enabled, so the mean of the observations is estimated as the observation offset $d$ and the latent state is left with a mean of zero. The result is shared as `SubspaceIdentificationResult`, and its singular values as `SingularValues`.

The parameters estimated by subspace identification are then mapped to the `ModelParameters` property of the `ExpectationMaximization` operator, which uses them as its starting point and refines them on the same batch. Once the EM algorithm is finished, the resulting parameters are used by `CreateKalmanFilter` to initialize a new model.

Once the EM algorithm is complete, the model is used in the `InferLatents` group node, which controls the data stream for inferring the system latents from new observations.

Subspace identification requires the number of time steps in the batch, minus twice the `MaxLag`, to be larger than the `MaxLag` multiplied by the number of observation dimensions. With 100 observation dimensions and a batch of 1000 time steps, `MaxLag` is set to `5`.

### Demo

The visualizer shows 4 graphs. The first graph represents the $n$ dimensional Gaussian observations that are being generated from the dynamical system. The second graph shows the log likelihood of the EM algorithm after each iteration. The third graph shows the true system state, along with the inferred system state once the EM algorithm completes. The fourth graph shows the 10 largest singular values from subspace identification.

The singular values indicate how many latent states the observations support. In this example the first two are several times larger than the rest, which matches the 2 dimensional latent state of the simulation. When the number of latent states is unknown, the `TargetNumStates` property can be set from where the singular values level off.

Because the EM algorithm starts from the subspace identification estimate, its log likelihood starts close to its final value and changes little over the iterations. The eigenvalues of the transition matrix estimated by subspace identification alone are already close to those of $\rho \cdot R(\omega)$.
