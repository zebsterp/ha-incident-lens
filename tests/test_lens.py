import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import ha_incident_lens as lens


def scan(*lines):
    return lens.scan(io.BytesIO(('\n'.join(lines)+'\n').encode()))


def row(when, level='WARNING', source='homeassistant.components.ecovacs', message='timeout'):
    return f'{when} {level} (MainThread) [{source}] {message}'


class LensTests(unittest.TestCase):
    def test_sample(self):
        root = Path(__file__).parents[1]
        b = lens.read_path(str(root/'examples'/'before.log'))
        a = lens.read_path(str(root/'examples'/'after.log'))
        self.assertEqual((b['event_count'], a['event_count']), (4,1))
        self.assertEqual(b['coverage']['unrecognized_or_continuation'], 2)
        self.assertEqual((b['per_observed_hour'], a['per_observed_hour']), (8,2))
        self.assertEqual(len(lens.compare(b,a)['changes']), 3)

    def test_data_minimization(self):
        private = 'https://private@example.test/a secretpassword 192.168.3.8 /user/private token=ABCDEF'
        r = scan(row('2027-01-01 10:00:00',message='login failed '+private), private)
        result = json.dumps(r)
        for secret in ['private', 'example.test', 'secretpassword', '192.168.3.8', 'ABCDEF', '2027-01-01']:
            self.assertNotIn(secret, result)
        self.assertEqual(r['groups'][0]['category'],'authentication')

    def test_unknown(self):
        r=scan(row('2027-01-01 10:00:00',source='my.private.123',message='arbitrary text'))
        self.assertEqual(r['groups'][0]['source'],'external')
        self.assertEqual(r['groups'][0]['category'],'other')

    def test_color_docker_and_offset(self):
        a='\x1b[31m2027-01-01T10:00:00.123456789Z '+row('2027-01-01 11:00:00+01:00')+'\x1b[0m'
        b=row('2027-01-01 10:01:00Z')
        r=scan(a,b)
        self.assertEqual(r['coverage']['observed_span_seconds'],60)
        self.assertEqual(r['relative_minute_counts'],[{'minute':0,'count':1},{'minute':1,'count':1}])

    def test_no_headers(self):
        with self.assertRaises(lens.InputError): scan('no valid headers')

    def test_mixed_timezone(self):
        with self.assertRaises(lens.InputError): scan(row('2027-01-01 10:00:00'),row('2027-01-01 10:01:00Z'))

    def test_invalid_date(self):
        r=scan(row('2027-99-01 10:00:00'),row('2027-01-01 10:00:00'))
        self.assertEqual(r['coverage']['unrecognized_or_continuation'],1)

    def test_out_of_order(self):
        r=scan(row('2027-01-01 10:02:00'),row('2027-01-01 10:00:00'))
        self.assertEqual(r['coverage']['observed_span_seconds'],120)
        self.assertEqual([x['minute'] for x in r['relative_minute_counts']],[0,2])

    def test_zero_duration(self):
        r=scan(row('2027-01-01 10:02:00'))
        self.assertIsNone(r['per_observed_hour'])
        self.assertIsNone(lens.compare(r,r)['changes'][0]['delta_per_observed_hour'])

    def test_no_events(self):
        r=scan(row('2027-01-01 10:00:00',level='INFO'),row('2027-01-01 10:02:00',level='DEBUG'))
        self.assertEqual(r['event_count'],0)
        self.assertEqual(r['per_observed_hour'],0)

    def test_oversize_stream(self):
        with patch.object(lens,'MAX_LINE', 256):
            r=scan('x'*600, row('2027-01-01 10:00:00'))
        self.assertEqual(r['coverage']['oversize_lines'],1)
        self.assertEqual(r['coverage']['lines'],2)

    def test_limit(self):
        with patch.object(lens,'MAX_BYTES', 5):
            with self.assertRaises(lens.InputError): scan(row('2027-01-01 10:00:00'))

    def test_compare_different_spans(self):
        a=scan(row('2027-01-01 10:00:00'),row('2027-01-01 11:00:00',level='INFO'))
        b=scan(row('2027-01-01 10:00:00'),row('2027-01-01 10:30:00',level='INFO'))
        g=lens.compare(a,b)['changes'][0]
        self.assertEqual((g['before_count'],g['after_count']),(1,1))
        self.assertEqual(g['delta_per_observed_hour'],1)

    def test_fraction_variants(self):
        for value in ('1', '12', '123456789'):
            a = lens.parse_stamp('2027-01-01T10:00:00.' + value + '+0300')
            self.assertEqual(a.microsecond, int(value[:6].ljust(6, '0')))
            self.assertEqual(a.utcoffset().total_seconds(), 10800)

    def test_fatal_and_notset(self):
        r = scan(row('2027-01-01 10:00:00',level='FATAL'), row('2027-01-01 10:01:00',level='NOTSET'))
        self.assertEqual(r['event_count'],1)
        self.assertEqual(r['groups'][0]['level'],'CRITICAL')
        self.assertEqual(r['coverage']['parsed_headers'],2)

    def test_anonymous_compare(self):
        r = scan(row('2027-01-01 10:00:00',source='custom_components.secret_name'))
        a = lens.anonymize(lens.compare(r,r))
        self.assertNotIn('secret_name',json.dumps(a))
        self.assertEqual(a['before']['groups'][0]['source'],a['changes'][0]['source'])
        self.assertEqual(a['after']['groups'][0]['source'],'source-001')
        self.assertIn('secret_name',json.dumps(r))

    def test_custom_source_and_warn(self):
        r=scan(row('2027-01-01 10:00:00',level='WARN',source='custom_components.example.sub'))
        self.assertEqual(r['groups'][0]['source'],'custom:example')
        self.assertEqual(r['groups'][0]['level'],'WARNING')

if __name__=='__main__': unittest.main()
