# Local test results (Python 3.12, Linux)

```text
test_anonymous_compare (test_lens.LensTests.test_anonymous_compare) ... ok
test_color_docker_and_offset (test_lens.LensTests.test_color_docker_and_offset) ... ok
test_compare_different_spans (test_lens.LensTests.test_compare_different_spans) ... ok
test_custom_source_and_warn (test_lens.LensTests.test_custom_source_and_warn) ... ok
test_data_minimization (test_lens.LensTests.test_data_minimization) ... ok
test_fatal_and_notset (test_lens.LensTests.test_fatal_and_notset) ... ok
test_fraction_variants (test_lens.LensTests.test_fraction_variants) ... ok
test_invalid_date (test_lens.LensTests.test_invalid_date) ... ok
test_limit (test_lens.LensTests.test_limit) ... ok
test_mixed_timezone (test_lens.LensTests.test_mixed_timezone) ... ok
test_no_events (test_lens.LensTests.test_no_events) ... ok
test_no_headers (test_lens.LensTests.test_no_headers) ... ok
test_out_of_order (test_lens.LensTests.test_out_of_order) ... ok
test_oversize_stream (test_lens.LensTests.test_oversize_stream) ... ok
test_sample (test_lens.LensTests.test_sample) ... ok
test_unknown (test_lens.LensTests.test_unknown) ... ok
test_zero_duration (test_lens.LensTests.test_zero_duration) ... ok

----------------------------------------------------------------------
Ran 17 tests in 0.001s

OK
before: 4 events, 8.000/h, observed span 1800.0s
after: 1 events, 2.000/h, observed span 1800.0s
source-001 authentication ERROR: 1 -> 0 (2.000/h -> 0.000/h)
source-001 timeout WARNING: 2 -> 1 (4.000/h -> 2.000/h)
source-002 connectivity ERROR: 1 -> 0 (2.000/h -> 0.000/h)
Compare equivalent logging settings and activity; observed span is not uptime; patterns are not causes.

```
