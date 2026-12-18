# Import libraries
import numpy as np
import remfile, h5py
from dandi.dandiapi import DandiAPIClient
from pynwb import NWBHDF5IO
import os

# set base directory to save data
base_dir = os.path.join(os.path.realpath(os.path.dirname(__file__)), "..", "..", "..", "..", "datasets")

# dandi dataset info
dandiset_ID = "000140"
dandi_filenames = [
    "sub-Jenkins/sub-Jenkins_ses-small_desc-train_behavior+ecephys.nwb"
]

# fraction of the recording used for estimating parameters, the rest is held out
train_fraction = 0.8

for dandi_filepath in dandi_filenames:

    print(f"Downloading and processing {dandi_filepath}...")

    # download data using remfile and dandi
    with DandiAPIClient() as client:
        asset = client.get_dandiset(dandiset_ID,
                                    "draft").get_asset_by_path(dandi_filepath)
        s3_path = asset.get_content_url(follow_redirects=1, strip_query=True)
        cache = remfile.DiskCache(os.path.join(base_dir, "remfile_cache"))
        rf = remfile.File(s3_path, disk_cache=cache)
        with h5py.File(rf, "r") as h:
            with NWBHDF5IO(file=h, mode="r") as io:
                nwbfile = io.read()
                # extract spike sorted units dataframe
                units_df = nwbfile.units.to_dataframe()
                # extract hand velocity and its timestamps, converting from mm/s to m/s
                hand_vel_series = nwbfile.processing["behavior"]["hand_vel"]
                hand_vel = hand_vel_series.data[:] / 1000
                hand_vel_times = hand_vel_series.timestamps[:]

    print(f"Data downloaded. Processing spikes...")

    # bin spikes
    n_clusters = units_df.shape[0]
    bin_size = 0.02

    spike_times = [units_df.iloc[n]['spike_times'] for n in range(n_clusters)]
    t_max = max(max(st) for st in spike_times if len(st) > 0)

    bin_edges = np.arange(0, t_max + bin_size, bin_size)
    bin_centers = (bin_edges[1:] + bin_edges[:-1]) / 2
    n_bins = len(bin_edges) - 1

    spike_counts = np.zeros((n_clusters, n_bins), dtype=int)

    for n, spikes in enumerate(spike_times):
        spike_counts[n], _ = np.histogram(spikes, bins=bin_edges)

    # transform binned spikes using square-root transform
    spike_counts = np.sqrt(spike_counts + 0.5)

    # average hand velocity within the same bins as the spikes
    n_dims = hand_vel.shape[1]
    bin_index = np.searchsorted(bin_edges, hand_vel_times, side="right") - 1
    in_range = (bin_index >= 0) & (bin_index < n_bins)
    samples_per_bin = np.bincount(bin_index[in_range], minlength=n_bins)
    binned_vel = np.full((n_dims, n_bins), np.nan)
    has_samples = samples_per_bin > 0
    for k in range(n_dims):
        vel_sum = np.bincount(bin_index[in_range], weights=hand_vel[in_range, k], minlength=n_bins)
        binned_vel[k, has_samples] = vel_sum[has_samples] / samples_per_bin[has_samples]
        # the recording has short gaps between trials, bins without samples are interpolated
        binned_vel[k] = np.interp(bin_centers, bin_centers[has_samples], binned_vel[k, has_samples])

    # split the recording in time into a training part and a held-out part
    n_train = int(n_bins * train_fraction)
    train_counts = spike_counts[:, :n_train]
    heldout_counts = spike_counts[:, n_train:]
    train_vel = binned_vel[:, :n_train]
    heldout_vel = binned_vel[:, n_train:]

    # the training part is saved as neurons x time, to be read as a single batch
    train_filename = dandi_filepath.split("/")[-1].replace(".nwb", ".bin")
    train_counts.astype(float).tofile(os.path.join(base_dir, train_filename))

    # the held-out part is saved as time x neurons, to be read one time bin at a time
    heldout_filename = train_filename.replace(".bin", "_heldout.bin")
    heldout_counts.T.astype(float).tofile(os.path.join(base_dir, heldout_filename))

    # hand velocity is saved with the same layouts as the spike counts
    train_vel_filename = train_filename.replace(".bin", "_hand_vel.bin")
    train_vel.astype(float).tofile(os.path.join(base_dir, train_vel_filename))

    heldout_vel_filename = heldout_filename.replace(".bin", "_hand_vel.bin")
    heldout_vel.T.astype(float).tofile(os.path.join(base_dir, heldout_vel_filename))

    print(f"Training data ({n_train} time bins) saved to {os.path.realpath(os.path.join(base_dir, train_filename))}")
    print(f"Held-out data ({n_bins - n_train} time bins) saved to {os.path.realpath(os.path.join(base_dir, heldout_filename))}")
    print(f"Training hand velocity ({n_dims} dimensions) saved to {os.path.realpath(os.path.join(base_dir, train_vel_filename))}")
    print(f"Held-out hand velocity ({n_dims} dimensions) saved to {os.path.realpath(os.path.join(base_dir, heldout_vel_filename))}")
