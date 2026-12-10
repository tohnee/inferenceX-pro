from copy import deepcopy
import unittest
from state import neighbors
class NeighborTest(unittest.TestCase):
    def setUp(self):
        self.x={str(i):{'bytes':'a','version':'v'} for i in [439301,439298]}
        self.y=deepcopy(self.x)
        del self.y['439301']
    def test_unaffected_row(self):
        self.assertEqual(neighbors(self.x,self.y),1)
    def test_rewrite_with_same_value(self):
        self.y['439298']['version']='v2'
        with self.assertRaises(AssertionError): neighbors(self.x,self.y)
    def test_unexpected_addition(self):
        self.y['55']={}
        with self.assertRaises(AssertionError): neighbors(self.x,self.y)
    def test_changed_bytes(self):
        self.y['439298']['bytes']='b'
        with self.assertRaises(AssertionError): neighbors(self.x,self.y)
if __name__=='__main__': unittest.main()
