
import ezdxf
import pickle
import sys
import os

def test_pickle():
    print("Testing ezdxf entity pickling...")
    try:
        doc = ezdxf.new('R2010')
        msp = doc.modelspace()
        line = msp.add_line((0, 0), (10, 10))
        
        print(f"Created entity: {line}")
        
        # Try pickling
        serialized = pickle.dumps(line)
        print(f"Pickle successful! Size: {len(serialized)} bytes")
        
        # Try unpickling
        restored = pickle.loads(serialized)
        print(f"Unpickle successful: {restored}")
        
        if restored.dxftype() == 'LINE':
             print("Type check passed.")
        else:
             print("Type check failed.")

    except Exception as e:
        print(f"Pickling failed: {e}")

if __name__ == "__main__":
    test_pickle()
